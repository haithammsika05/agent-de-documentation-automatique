"""Évaluation de la fidélité au code (anti-hallucination) sur D5_test."""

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

from app.analyzer.ast_analyzer import analyze_python_source  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.generator.grounding import build_module_inventory, verify_text_grounding  # noqa: E402
from app.generator.llm_agent import LLMAgent  # noqa: E402
from evaluation.evaluate_openapi import _get_ollama_models, _model_present  # noqa: E402
from evaluation.evaluate_rouge import load_d5_docstring_samples, strip_docstring  # noqa: E402

RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"


def evaluate_faithfulness_config(
    samples: list[dict[str, Any]],
    provider: str = "none",
    model_name: str = "qwen2.5-coder:7b",
) -> dict[str, Any]:
    """Mesure le score de fidélité au code et le taux de réponses sans symbole inventé."""
    agent = LLMAgent(Settings(_env_file=None, llm_provider=provider, llm_model=model_name))
    scores: list[float] = []
    grounded_count = 0

    for sample in samples:
        stripped = strip_docstring(sample["code"])
        ast_info = analyze_python_source(stripped, sample["file_path"])
        ast_info["module_name"] = sample.get("symbol", ast_info["module_name"])
        desc = agent.describe_module(ast_info)
        inv = build_module_inventory(ast_info)
        report = verify_text_grounding(desc.summary, inv)
        scores.append(report.score)
        if report.is_grounded:
            grounded_count += 1

    total = len(samples)
    avg_score = round(sum(scores) / total, 4) if total else 0.0
    rate = round(100.0 * grounded_count / total, 2) if total else 0.0
    return {
        "available": True,
        "count": total,
        "grounded_count": grounded_count,
        "hallucination_free_pct": rate,
        "avg_grounding_score": avg_score,
    }


def run_faithfulness_evaluation(
    limit: int | None = None,
    base_model: str | None = None,
    finetuned_model: str | None = None,
) -> dict[str, Any]:
    """Compare la fidélité au code entre AST déterministe, modèle de base et modèle affiné."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    samples = load_d5_docstring_samples(limit=limit)

    base_name = base_model or os.getenv("BASE_MODEL", "qwen2.5-coder:7b")
    ft_name = finetuned_model or os.getenv("FINETUNED_MODEL", "autodoc-coder")
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    installed = _get_ollama_models(ollama_url)

    configs: dict[str, Any] = {
        "deterministic_ast": evaluate_faithfulness_config(samples, provider="none")
    }

    if installed and _model_present(base_name, installed):
        configs[f"base_model ({base_name})"] = evaluate_faithfulness_config(samples, provider="ollama", model_name=base_name)
    else:
        configs[f"base_model ({base_name})"] = {
            "available": False,
            "reason": f"Ollama indisponible ou modèle `{base_name}` absent sur {ollama_url}",
        }

    if installed and _model_present(ft_name, installed):
        configs[f"finetuned_model ({ft_name})"] = evaluate_faithfulness_config(samples, provider="ollama", model_name=ft_name)
    else:
        configs[f"finetuned_model ({ft_name})"] = {
            "available": False,
            "reason": f"Modèle affiné `{ft_name}` non installé dans Ollama (`ollama create {ft_name} -f training/Modelfile`)",
        }

    output = {
        "dataset": "D5_test (docstring_generation — fidélité AST)",
        "num_samples": len(samples),
        "configurations": configs,
    }
    (RESULTS_DIR / "faithfulness_results.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    avail = [(name, cfg) for name, cfg in configs.items() if cfg.get("available")]
    if avail:
        fig, ax = plt.subplots(figsize=(7, 4))
        names = [n for n, _ in avail]
        vals = [c["hallucination_free_pct"] for _, c in avail]
        ax.bar(names, vals, color=["#0284c7", "#6366f1", "#16a34a"][: len(names)])
        ax.set_ylim(0, 110)
        ax.set_ylabel("Fidélité sans hallucination (%)")
        ax.set_title("Fidélité au code source sur D5_test")
        plt.tight_layout()
        fig.savefig(RESULTS_DIR / "faithfulness_comparison.png", dpi=150)
        plt.close(fig)

    return output


if __name__ == "__main__":
    print(json.dumps(run_faithfulness_evaluation(), indent=2, ensure_ascii=False))
