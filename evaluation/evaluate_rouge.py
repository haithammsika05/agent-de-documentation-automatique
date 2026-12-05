"""Évaluation ROUGE-L de la documentation générée par AutoDoc AI sur le jeu de test D5."""

from __future__ import annotations

import ast
import json
import os
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from rouge_score import rouge_scorer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analyzer.ast_analyzer import analyze_python_source  # noqa: E402
from app.generator.llm_agent import LLMAgent  # noqa: E402

D5_PATH = PROJECT_ROOT / "dataset" / "D5_test" / "test.jsonl"
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"


def strip_docstring(code: str) -> str:
    """Supprime la docstring existante du code d'entrée pour éviter toute fuite de référence."""
    try:
        tree = ast.parse(code)
        if tree.body and isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn = tree.body[0]
            if (
                fn.body
                and isinstance(fn.body[0], ast.Expr)
                and isinstance(fn.body[0].value, ast.Constant)
                and isinstance(fn.body[0].value.value, str)
            ):
                fn.body = fn.body[1:] or [ast.Pass()]
                return ast.unparse(fn)
    except Exception:
        pass
    return code


def compute_rouge_l(predictions: list[str], references: list[str]) -> dict[str, Any]:
    """Calcule les scores ROUGE-L moyens (Précision, Rappel, F1) et le détail par exemple."""
    if len(predictions) != len(references):
        raise ValueError("Les listes `predictions` et `references` doivent avoir la même taille.")
    if not predictions:
        return {"count": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0, "per_sample": []}

    scorer = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)
    per_sample: list[dict[str, float]] = []
    for pred, ref in zip(predictions, references):
        scores = scorer.score(ref, pred)["rougeL"]
        per_sample.append(
            {
                "precision": round(scores.precision, 4),
                "recall": round(scores.recall, 4),
                "f1": round(scores.fmeasure, 4),
            }
        )

    n = len(per_sample)
    return {
        "count": n,
        "precision": round(sum(s["precision"] for s in per_sample) / n, 4),
        "recall": round(sum(s["recall"] for s in per_sample) / n, 4),
        "f1": round(sum(s["f1"] for s in per_sample) / n, 4),
        "per_sample": per_sample,
    }


def load_d5_docstring_samples(limit: int | None = None) -> list[dict[str, Any]]:
    """Charge les exemples de génération de docstrings depuis D5_test/test.jsonl."""
    rows = [json.loads(line) for line in D5_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    samples = [r for r in rows if r.get("task_type") == "docstring_generation"]
    return samples[:limit] if limit is not None else samples


def generate_backend_summaries(
    samples: list[dict[str, Any]],
    provider: str = "none",
    model_name: str = "qwen2.5:3b",
) -> list[str]:
    """Génère des descriptions via le module backend `LLMAgent` de Haitham sans modifier le backend."""
    prev_provider = os.environ.get("LLM_PROVIDER")
    prev_model = os.environ.get("LLM_MODEL")
    os.environ["LLM_PROVIDER"] = provider
    os.environ["LLM_MODEL"] = model_name
    try:
        agent = LLMAgent()
        outputs: list[str] = []
        for sample in samples:
            stripped = strip_docstring(sample["code"])
            ast_info = analyze_python_source(stripped, sample["file_path"])
            ast_info["module_name"] = sample.get("symbol", ast_info["module_name"])
            desc = agent.describe_module(ast_info)
            outputs.append(desc.summary)
        return outputs
    finally:
        if prev_provider is None:
            os.environ.pop("LLM_PROVIDER", None)
        else:
            os.environ["LLM_PROVIDER"] = prev_provider
        if prev_model is None:
            os.environ.pop("LLM_MODEL", None)
        else:
            os.environ["LLM_MODEL"] = prev_model


def is_ollama_available(url: str = "http://localhost:11434/api/tags") -> bool:
    """Vérifie si le serveur local Ollama est accessible."""
    try:
        import requests

        resp = requests.get(url, timeout=1.5)
        return resp.ok
    except Exception:
        return False


def get_installed_ollama_models(base_url: str = "http://localhost:11434") -> list[str]:
    """Retourne les modèles présents sur le serveur Ollama local."""
    try:
        import requests

        resp = requests.get(f"{base_url.rstrip('/')}/api/tags", timeout=1.5)
        if not resp.ok:
            return []
        return [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
    except Exception:
        return []


def run_rouge_evaluation(
    limit: int | None = None,
    base_model: str | None = None,
    finetuned_model: str | None = None,
) -> dict[str, Any]:
    """Exécute l'évaluation ROUGE-L (AST vs modèle de base vs modèle affiné) sur D5."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    samples = load_d5_docstring_samples(limit=limit)
    references = [s["reference_doc"] for s in samples]

    preds_det = generate_backend_summaries(samples, provider="none")
    metrics_det = compute_rouge_l(preds_det, references)

    configs: dict[str, Any] = {
        "deterministic_ast": {
            "available": True,
            "metrics": {k: v for k, v in metrics_det.items() if k != "per_sample"},
            "predictions": preds_det,
        }
    }

    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    installed = get_installed_ollama_models(ollama_url)
    base_name = base_model or os.getenv("BASE_MODEL", "qwen2.5-coder:7b")
    ft_name = finetuned_model or os.getenv("FINETUNED_MODEL", "autodoc-coder")

    for label, target in [(f"base_model ({base_name})", base_name), (f"finetuned_model ({ft_name})", ft_name)]:
        if installed and any(m == target or m.startswith(f"{target}:") for m in installed):
            preds_llm = generate_backend_summaries(samples, provider="ollama", model_name=target)
            metrics_llm = compute_rouge_l(preds_llm, references)
            configs[label] = {
                "available": True,
                "metrics": {k: v for k, v in metrics_llm.items() if k != "per_sample"},
                "predictions": preds_llm,
            }
        else:
            configs[label] = {
                "available": False,
                "reason": f"Serveur Ollama inaccessible ou modèle `{target}` absent sur {ollama_url}",
            }

    output = {
        "dataset": "D5_test (docstring_generation)",
        "num_samples": len(samples),
        "configurations": {
            name: {k: v for k, v in cfg.items() if k != "predictions"}
            for name, cfg in configs.items()
        },
        "samples_meta": [{"id": s["id"], "repo": s["repo"], "symbol": s["symbol"]} for s in samples],
    }

    (RESULTS_DIR / "rouge_results.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Graphique comparatif
    labels = []
    f1_scores = []
    prec_scores = []
    rec_scores = []
    for name, cfg in configs.items():
        if cfg.get("available"):
            labels.append(name)
            prec_scores.append(cfg["metrics"]["precision"])
            rec_scores.append(cfg["metrics"]["recall"])
            f1_scores.append(cfg["metrics"]["f1"])

    fig, ax = plt.subplots(figsize=(7, 4))
    x = range(len(labels))
    width = 0.25
    ax.bar([i - width for i in x], prec_scores, width=width, label="Precision", color="#38bdf8")
    ax.bar(x, rec_scores, width=width, label="Recall", color="#0284c7")
    ax.bar([i + width for i in x], f1_scores, width=width, label="ROUGE-L F1", color="#1e3a8a")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Score")
    ax.set_title("Évaluation ROUGE-L sur D5_test")
    ax.legend()
    plt.tight_layout()
    fig.savefig(RESULTS_DIR / "rouge_comparison.png", dpi=150)
    plt.close(fig)

    return {**output, "_predictions_cache": {k: v.get("predictions", []) for k, v in configs.items() if v.get("available")}}


if __name__ == "__main__":
    res = run_rouge_evaluation()
    printable = {k: v for k, v in res.items() if k != "_predictions_cache"}
    print(json.dumps(printable, indent=2, ensure_ascii=False))
