"""Tests unitaires pour les modules d'évaluation (OpenAPI, fidélité, écarts, rapport final)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

pytest.importorskip("matplotlib")
pytest.importorskip("sklearn")
pytest.importorskip("rouge_score")

from evaluation.evaluate_discrepancies import compute_classification_metrics  # noqa: E402
from evaluation.evaluate_faithfulness import evaluate_faithfulness_config  # noqa: E402
from evaluation.evaluate_openapi import evaluate_openapi_config, load_d5_api_samples  # noqa: E402
from evaluation.evaluate_rouge import load_d5_docstring_samples  # noqa: E402


def test_openapi_and_faithfulness_evaluators_on_d5_subset() -> None:
    """Vérifie les métriques de validité OpenAPI et fidélité au code sur un sous-ensemble D5."""
    api_samples = load_d5_api_samples(limit=4)
    openapi_res = evaluate_openapi_config(api_samples, provider="none")
    assert openapi_res["count"] == 4
    assert openapi_res["validity_pct"] == 100.0

    doc_samples = load_d5_docstring_samples(limit=4)
    faith_res = evaluate_faithfulness_config(doc_samples, provider="none")
    assert faith_res["count"] == 4
    assert faith_res["hallucination_free_pct"] == 100.0


def test_discrepancy_classification_metrics() -> None:
    """Vérifie le calcul Precision / Recall / F1 / matrice de confusion."""
    m = compute_classification_metrics(
        ["coherent", "missing", "obsolete", "incorrect"],
        ["coherent", "missing", "obsolete", "incorrect"],
    )
    assert m["accuracy"] == 1.0
    assert m["macro_avg"]["f1"] == 1.0
