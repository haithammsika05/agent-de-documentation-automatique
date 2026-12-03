"""Tests unitaires des scripts de nettoyage, découpage et validation (Étape 3)."""

from pathlib import Path

from dataset.scripts.clean_data import clean_dataset_records, sanitize_secrets
from dataset.scripts.split_dataset import assign_repo_splits, verify_no_project_leakage
from dataset.scripts.validate_data import validate_all_datasets

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = PROJECT_ROOT / "dataset"


def test_sanitize_secrets_redacts_sensitive_tokens() -> None:
    """Vérifie la neutralisation des clés API et tokens potentiels."""
    raw = 'api_key = "supersecretvalue12345" and ghp_abcdefghijklmnopqrstuv1234'
    cleaned, hits = sanitize_secrets(raw)
    assert hits == 2
    assert "supersecretvalue12345" not in cleaned
    assert "ghp_" not in cleaned
    assert "[REDACTED]" in cleaned


def test_clean_dataset_records_dedup_license_and_fields() -> None:
    """Vérifie le filtrage par licence, champs obligatoires et déduplication."""
    sample = [
        {
            "id": "1",
            "repo": "org/a",
            "commit": "abc",
            "license": "MIT",
            "language": "python",
            "file_path": "a.py",
            "symbol": "foo",
            "code": "def foo(x):\n    return x + 1",
            "signature": "def foo(x)",
            "reference_doc": "Retourne x + 1 de manière fiable.",
            "split": "train",
        },
        # Doublon exact
        {
            "id": "1",
            "repo": "org/a",
            "commit": "abc",
            "license": "MIT",
            "language": "python",
            "file_path": "a.py",
            "symbol": "foo",
            "code": "def foo(x):\n    return x + 1",
            "signature": "def foo(x)",
            "reference_doc": "Retourne x + 1 de manière fiable.",
            "split": "train",
        },
        # Licence non autorisée
        {
            "id": "2",
            "repo": "org/b",
            "commit": "def",
            "license": "PROPRIETARY",
            "language": "python",
            "file_path": "b.py",
            "symbol": "bar",
            "code": "def bar():\n    pass",
            "signature": "def bar()",
            "reference_doc": "Fonction propriétaire.",
            "split": "train",
        },
        # Champ manquant (reference_doc absent)
        {
            "id": "3",
            "repo": "org/c",
            "commit": "ghi",
            "license": "MIT",
            "language": "python",
            "file_path": "c.py",
            "symbol": "baz",
            "code": "def baz():\n    return 1",
            "signature": "def baz()",
            "split": "train",
        },
    ]

    cleaned, report = clean_dataset_records("D1", sample)
    assert len(cleaned) == 1
    assert report["dropped_duplicates"] == 1
    assert report["dropped_license"] == 1
    assert report["dropped_missing_fields"] == 1


def test_assign_repo_splits_prevents_project_leakage() -> None:
    """Vérifie que le découpage par projet garantit zéro chevauchement entre splits."""
    rows = []
    for repo_idx in range(10):
        repo_name = f"org/repo_{repo_idx}"
        for j in range(10):
            rows.append({"repo": repo_name, "id": f"{repo_idx}_{j}"})

    mapping = assign_repo_splits(rows, fixed_test_repos={"org/repo_9"})
    for r in rows:
        r["split"] = mapping[r["repo"]]

    overlaps = verify_no_project_leakage(rows)
    assert overlaps["train_validation"] == []
    assert overlaps["train_test"] == []
    assert overlaps["validation_test"] == []
    assert mapping["org/repo_9"] == "test"


def test_validate_all_datasets_real_data() -> None:
    """Vérifie la validation complète des datasets réels D1..D5."""
    result = validate_all_datasets(DATASET_DIR, write_stats=False)
    assert result["valid"] is True, f"Erreurs : {result['errors']}"
    assert result["statistics"]["counts"]["D1_code_docstrings"] >= 100
    assert result["statistics"]["counts"]["D5_test"] >= 30
