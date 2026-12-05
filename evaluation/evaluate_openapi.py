"""Évaluation de la validité OpenAPI 3 (modèle déterministe AST, modèle de base et modèle affiné)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analyzer.endpoint_detector import detect_endpoints_in_source  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.generator.llm_agent import LLMAgent  # noqa: E402
from app.generator.openapi_generator import generate_openapi_spec, validate_openapi_spec  # noqa: E402

D5_PATH = PROJECT_ROOT / "dataset" / "D5_test" / "test.jsonl"
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"


def load_d5_api_samples(limit: int | None = None) -> list[dict[str, Any]]:
    """Charge les exemples `api_documentation` du jeu de test indépendant D5."""
    rows = [json.loads(line) for line in D5_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    samples = [r for r in rows if r.get("task_type") == "api_documentation"]
    return samples[:limit] if limit is not None else samples


def _get_ollama_models(base_url: str = "http://localhost:11434") -> list[str]:
    try:
        import requests

        resp = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=1.5)
        if not resp.ok:
            return []
        return [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
    except Exception:
        return []


def _model_present(target: str, installed: list[str]) -> bool:
    return any(m == target or m.startswith(f"{target}:") for m in installed)


def evaluate_openapi_config(
    samples: list[dict[str, Any]],
    provider: str = "none",
    model_name: str = "qwen2.5-coder:7b",
) -> dict[str, Any]:
    """Mesure le taux de spécifications OpenAPI 3.x strictement valides sur D5 (`api_documentation`)."""
    agent = LLMAgent(Settings(_env_file=None, llm_provider=provider, llm_model=model_name))
    valid_count = 0
    invalid_details: list[dict[str, Any]] = []

    for sample in samples:
        code = str(sample.get("code", ""))
        rel_path = str(sample.get("file_path", "api.py"))
        eps = detect_endpoints_in_source(code, rel_path)
        if not eps:
            # Fallback sur la signature minimale déclarée dans l'échantillon
            methods = sample.get("http_methods", ["GET"])
            eps = [
                {
                    "file_path": rel_path,
                    "framework": sample.get("framework", "FastAPI"),
                    "method": m,
                    "path": sample.get("endpoint_path", "/"),
                    "function_name": sample.get("symbol", "endpoint"),
                    "path_parameters": [
                        p["name"] for p in sample.get("parameters", []) if p.get("in") == "path"
                    ],
                    "query_parameters": [
                        {"name": p["name"], "type": p.get("type", "string")}
                        for p in sample.get("parameters", [])
                        if p.get("in") != "path"
                    ],
                    "request_body": "none",
                    "response_type": "unknown",
                    "docstring": "unknown",
                    "line": 1,
                }
                for m in methods
            ]
        endpoints_result = {"project_name": sample.get("repo", "api"), "total_endpoints": len(eps), "endpoints": eps}
        try:
            spec = generate_openapi_spec(sample.get("repo", "api"), endpoints_result, agent=agent, max_retries=2)
            ok, errs = validate_openapi_spec(spec)
        except Exception as exc:
            ok, errs = False, [str(exc)]

        if ok:
            valid_count += 1
        else:
            invalid_details.append({"id": sample.get("id"), "errors": errs})

    total = len(samples)
    rate = round(100.0 * valid_count / total, 2) if total else 0.0
    return {
        "available": True,
        "count": total,
        "valid_count": valid_count,
        "validity_pct": rate,
        "invalid_samples": invalid_details[:5],
    }


def run_openapi_evaluation(
    limit: int | None = None,
    base_model: str | None = None,
    finetuned_model: str | None = None,
) -> dict[str, Any]:
    """Compare la validité OpenAPI 3 entre AST déterministe, modèle de base et modèle affiné."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    samples = load_d5_api_samples(limit=limit)

    base_name = base_model or os.getenv("BASE_MODEL", "qwen2.5-coder:7b")
    ft_name = finetuned_model or os.getenv("FINETUNED_MODEL", "autodoc-coder")
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    installed = _get_ollama_models(ollama_url)

    configs: dict[str, Any] = {
        "deterministic_ast": evaluate_openapi_config(samples, provider="none")
    }

    if installed and _model_present(base_name, installed):
        configs[f"base_model ({base_name})"] = evaluate_openapi_config(samples, provider="ollama", model_name=base_name)
    else:
        configs[f"base_model ({base_name})"] = {
            "available": False,
            "reason": f"Ollama indisponible ou modèle `{base_name}` absent sur {ollama_url}",
        }

    if installed and _model_present(ft_name, installed):
        configs[f"finetuned_model ({ft_name})"] = evaluate_openapi_config(samples, provider="ollama", model_name=ft_name)
    else:
        configs[f"finetuned_model ({ft_name})"] = {
            "available": False,
            "reason": f"Modèle affiné `{ft_name}` non installé dans Ollama (`ollama create {ft_name} -f training/Modelfile`)",
        }

    output = {
        "dataset": "D5_test (api_documentation)",
        "num_samples": len(samples),
        "configurations": configs,
    }
    (RESULTS_DIR / "openapi_results.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    avail = [(name, cfg) for name, cfg in configs.items() if cfg.get("available")]
    if avail:
        fig, ax = plt.subplots(figsize=(7, 4))
        names = [n for n, _ in avail]
        vals = [c["validity_pct"] for _, c in avail]
        ax.bar(names, vals, color=["#0284c7", "#6366f1", "#16a34a"][: len(names)])
        ax.set_ylim(0, 110)
        ax.set_ylabel("Validité OpenAPI 3 (%)")
        ax.set_title("Validité OpenAPI 3 sur D5_test")
        plt.tight_layout()
        fig.savefig(RESULTS_DIR / "openapi_comparison.png", dpi=150)
        plt.close(fig)

    return output


if __name__ == "__main__":
    print(json.dumps(run_openapi_evaluation(), indent=2, ensure_ascii=False))
