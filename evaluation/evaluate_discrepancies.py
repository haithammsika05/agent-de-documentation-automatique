"""Évaluation Precision, Recall et F1-score de la détection des écarts (D4/D5)."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from sklearn.metrics import classification_report, confusion_matrix, precision_recall_fscore_support

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analyzer.code_extractor import extract_project_code  # noqa: E402
from app.analyzer.endpoint_detector import detect_project_endpoints  # noqa: E402
from app.detector.diff_detector import detect_discrepancies  # noqa: E402

D5_PATH = PROJECT_ROOT / "dataset" / "D5_test" / "test.jsonl"
D4_PATH = PROJECT_ROOT / "dataset" / "D4_anomalies" / "anomalies.jsonl"
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"
LABELS = ["coherent", "missing", "obsolete", "incorrect"]


def compute_classification_metrics(
    y_true: list[str], y_pred: list[str], labels: list[str] | None = None
) -> dict[str, Any]:
    """Calcule Précision, Rappel, F1-score (macro/weighted/par classe) et matrice de confusion."""
    eval_labels = labels or LABELS
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, y_pred, labels=eval_labels, average=None, zero_division=0
    )
    p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=eval_labels, average="macro", zero_division=0
    )
    p_weighted, r_weighted, f1_weighted, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=eval_labels, average="weighted", zero_division=0
    )
    cm = confusion_matrix(y_true, y_pred, labels=eval_labels)
    report_dict = classification_report(
        y_true, y_pred, labels=eval_labels, output_dict=True, zero_division=0
    )

    per_class = {
        lbl: {
            "precision": round(float(precision[i]), 4),
            "recall": round(float(recall[i]), 4),
            "f1": round(float(f1[i]), 4),
            "support": int(support[i]),
        }
        for i, lbl in enumerate(eval_labels)
    }

    return {
        "accuracy": round(float(report_dict.get("accuracy", 0.0)), 4),
        "macro_avg": {
            "precision": round(float(p_macro), 4),
            "recall": round(float(r_macro), 4),
            "f1": round(float(f1_macro), 4),
        },
        "weighted_avg": {
            "precision": round(float(p_weighted), 4),
            "recall": round(float(r_weighted), 4),
            "f1": round(float(f1_weighted), 4),
        },
        "per_class": per_class,
        "confusion_matrix": {"labels": eval_labels, "matrix": cm.tolist()},
    }


def predict_with_haitham_backend(sample: dict[str, Any]) -> str:
    """Exécute `detect_discrepancies` du backend sur un échantillon isolé en répertoire temporaire."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        root = Path(tmp_dir)
        py_rel = Path(sample.get("file_path", "module.py")).name
        (root / py_rel).write_text(sample["code"], encoding="utf-8")

        doc_text = sample.get("documentation") or ""
        readme_body = f"# {sample.get('symbol', 'module')}\n\n{doc_text}\n"
        (root / "README.md").write_text(readme_body, encoding="utf-8")

        extracted = extract_project_code(root, [py_rel])
        endpoints = detect_project_endpoints(root, [py_rel])
        discrepancies = detect_discrepancies(root, extracted, endpoints)

        if not discrepancies:
            return "coherent"
        types = {d.get("type") for d in discrepancies}
        for candidate in ("incorrect", "obsolete", "missing"):
            if candidate in types:
                return candidate
        return "coherent"


def run_discrepancy_evaluation(use_d5: bool = True) -> dict[str, Any]:
    """Évalue le détecteur d'écarts du backend sur D5_test (ou D4 test)."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if use_d5:
        rows = [json.loads(l) for l in D5_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
        samples = [r for r in rows if r.get("task_type") == "discrepancy_detection"]
        ds_name = "D5_test (discrepancy_detection)"
    else:
        rows = [json.loads(l) for l in D4_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
        samples = [r for r in rows if r.get("split") == "test"]
        ds_name = "D4_anomalies (split=test)"

    y_true = [s["label"] for s in samples]
    y_pred = [predict_with_haitham_backend(s) for s in samples]
    metrics = compute_classification_metrics(y_true, y_pred, labels=LABELS)

    output = {
        "dataset": ds_name,
        "num_samples": len(samples),
        "backend_detector": "backend/app/detector/diff_detector.py",
        "metrics": metrics,
        "observations": (
            "Le détecteur backend actuel gère `missing` (absence de docstring) mais ne classe pas "
            "`obsolete` (signature modifiée) ni `incorrect` (contradiction sémantique), comme relevé "
            "dans `docs/rapport_audit_partie1.md`."
        ),
    }

    (RESULTS_DIR / "discrepancy_results.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Graphique des F1 par classe + matrice de confusion
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    per_cls = metrics["per_class"]
    axes[0].bar(LABELS, [per_cls[l]["f1"] for l in LABELS], color=["#16a34a", "#f59e0b", "#ea580c", "#dc2626"])
    axes[0].set_ylim(0, 1.05)
    axes[0].set_title("F1-score par catégorie d'écart")
    axes[0].set_ylabel("F1-score")

    cm = metrics["confusion_matrix"]["matrix"]
    axes[1].imshow(cm, cmap="Blues")
    axes[1].set_xticks(range(len(LABELS)))
    axes[1].set_yticks(range(len(LABELS)))
    axes[1].set_xticklabels(LABELS, rotation=25, ha="right")
    axes[1].set_yticklabels(LABELS)
    axes[1].set_xlabel("Prédit")
    axes[1].set_ylabel("Réel")
    axes[1].set_title("Matrice de confusion")
    for i in range(len(LABELS)):
        for j in range(len(LABELS)):
            axes[1].text(j, i, str(cm[i][j]), ha="center", va="center", color="black")

    plt.tight_layout()
    fig.savefig(RESULTS_DIR / "discrepancy_metrics.png", dpi=150)
    plt.close(fig)

    return output


if __name__ == "__main__":
    print(json.dumps(run_discrepancy_evaluation(), indent=2, ensure_ascii=False))
