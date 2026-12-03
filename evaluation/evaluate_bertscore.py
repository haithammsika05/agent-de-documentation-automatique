"""Évaluation BERTScore (similarité sémantique) sur D5_test."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

from evaluation.evaluate_rouge import (
    generate_backend_summaries,
    is_ollama_available,
    load_d5_docstring_samples,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"
DEFAULT_MODEL = "distilbert-base-multilingual-cased"


def compute_bertscore(
    predictions: list[str],
    references: list[str],
    model_type: str = DEFAULT_MODEL,
) -> dict[str, Any]:
    """Calcule BERTScore (Precision, Recall, F1) via la bibliothèque `bert_score`."""
    try:
        from bert_score import score as bert_score_fn  # type: ignore import-not-found
    except ImportError as exc:
        return {
            "available": False,
            "reason": f"Package `bert-score` non installé ({exc}).",
        }

    if len(predictions) != len(references):
        raise ValueError("Les listes `predictions` et `references` doivent avoir la même taille.")
    if not predictions:
        return {"available": True, "count": 0, "precision": 0.0, "recall": 0.0, "f1": 0.0}

    p_tensor, r_tensor, f1_tensor = bert_score_fn(
        predictions,
        references,
        model_type=model_type,
        verbose=False,
    )
    return {
        "available": True,
        "model_type": model_type,
        "count": len(predictions),
        "precision": round(float(p_tensor.mean().item()), 4),
        "recall": round(float(r_tensor.mean().item()), 4),
        "f1": round(float(f1_tensor.mean().item()), 4),
    }


def run_bertscore_evaluation(limit: int | None = None, model_type: str = DEFAULT_MODEL) -> dict[str, Any]:
    """Exécute BERTScore sur D5_test et sauvegarde résultats et graphique."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    samples = load_d5_docstring_samples(limit=limit)
    references = [s["reference_doc"] for s in samples]

    preds_det = generate_backend_summaries(samples, provider="none")
    configs: dict[str, Any] = {
        "deterministic_ast": compute_bertscore(preds_det, references, model_type=model_type)
    }

    if is_ollama_available():
        preds_llm = generate_backend_summaries(samples, provider="ollama", model_name="qwen2.5:3b")
        configs["ollama_qwen2.5_3b"] = compute_bertscore(preds_llm, references, model_type=model_type)
    else:
        configs["ollama_qwen2.5_3b"] = {
            "available": False,
            "reason": "Serveur Ollama local inaccessible sur http://localhost:11434",
        }

    output = {
        "dataset": "D5_test (docstring_generation)",
        "num_samples": len(samples),
        "model_type": model_type,
        "configurations": configs,
    }
    (RESULTS_DIR / "bertscore_results.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    avail = [(name, cfg) for name, cfg in configs.items() if cfg.get("available")]
    if avail:
        fig, ax = plt.subplots(figsize=(7, 4))
        names = [n for n, _ in avail]
        f1s = [c["f1"] for _, c in avail]
        ax.bar(names, f1s, color=["#0284c7", "#1e3a8a"][: len(names)])
        ax.set_ylim(0, 1.0)
        ax.set_ylabel("BERTScore F1")
        ax.set_title(f"BERTScore F1 sur D5_test ({model_type})")
        plt.tight_layout()
        fig.savefig(RESULTS_DIR / "bertscore_comparison.png", dpi=150)
        plt.close(fig)

    return output


if __name__ == "__main__":
    print(json.dumps(run_bertscore_evaluation(), indent=2, ensure_ascii=False))
