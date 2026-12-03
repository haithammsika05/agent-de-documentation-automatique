"""Tests unitaires du module d'évaluation (Étape 7)."""

from pathlib import Path

from evaluation.evaluate_coverage import evaluate_project_coverage
from evaluation.evaluate_discrepancies import compute_classification_metrics
from evaluation.evaluate_rouge import compute_rouge_l, strip_docstring

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_strip_docstring_removes_only_docstring() -> None:
    """Vérifie que strip_docstring retire la docstring sans perdre la signature."""
    src = 'def add(a: int, b: int) -> int:\n    """Add two numbers."""\n    return a + b\n'
    stripped = strip_docstring(src)
    assert "Add two numbers" not in stripped
    assert "def add(a: int, b: int)" in stripped


def test_compute_rouge_l_exact_and_partial() -> None:
    """Vérifie le calcul ROUGE-L sur des textes connus."""
    res_exact = compute_rouge_l(["hello world"], ["hello world"])
    assert res_exact["f1"] == 1.0

    res_partial = compute_rouge_l(["hello"], ["hello world"])
    assert 0.5 < res_partial["f1"] < 1.0


def test_compute_classification_metrics_precision_recall_f1() -> None:
    """Vérifie le calcul Précision / Rappel / F1 et la matrice de confusion."""
    y_true = ["coherent", "missing", "obsolete", "incorrect"]
    y_pred = ["coherent", "missing", "missing", "coherent"]
    metrics = compute_classification_metrics(y_true, y_pred)
    assert metrics["accuracy"] == 0.5
    assert metrics["per_class"]["missing"]["recall"] == 1.0
    assert metrics["per_class"]["missing"]["precision"] == 0.5
    assert len(metrics["confusion_matrix"]["matrix"]) == 4


def test_evaluate_project_coverage_on_sample_project() -> None:
    """Vérifie le calcul réel de couverture sur `backend/examples/sample_python_project`."""
    sample_dir = PROJECT_ROOT / "backend" / "examples" / "sample_python_project"
    cov = evaluate_project_coverage(sample_dir, "sample_python_project")
    assert cov["total_documentable_elements"] > 0
    assert cov["coverage_after_pct"] >= cov["coverage_before_pct"]
