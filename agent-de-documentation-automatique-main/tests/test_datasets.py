"""Tests automatisés de validation des datasets D1 à D5 (Étape 2)."""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = PROJECT_ROOT / "dataset"

D1_PATH = DATASET_DIR / "D1_code_docstrings" / "data.jsonl"
D2_PATH = DATASET_DIR / "D2_projects" / "projects.jsonl"
D3_PATH = DATASET_DIR / "D3_api_openapi" / "api.jsonl"
D4_PATH = DATASET_DIR / "D4_anomalies" / "anomalies.jsonl"
D5_PATH = DATASET_DIR / "D5_test" / "test.jsonl"

ALLOWED_SPLITS = {"train", "validation", "test"}
ALLOWED_D4_LABELS = {"coherent", "obsolete", "missing", "incorrect"}


def _load_jsonl(path: Path) -> list[dict]:
    assert path.is_file(), f"Fichier dataset introuvable : {path}"
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) > 0, f"Le fichier {path} est vide."
    return [json.loads(line) for line in lines]


def test_d1_schema_and_splits() -> None:
    """Vérifie tous les champs obligatoires de D1 et l'absence de fuite entre splits."""
    rows = _load_jsonl(D1_PATH)
    required = {
        "id",
        "repo",
        "commit",
        "license",
        "language",
        "file_path",
        "symbol",
        "code",
        "signature",
        "reference_doc",
        "split",
    }
    ids = set()
    repos_by_split: dict[str, set[str]] = {"train": set(), "validation": set(), "test": set()}

    for row in rows:
        missing = required - set(row.keys())
        assert not missing, f"Champs manquants dans D1 ({row.get('id')}): {missing}"
        assert row["id"] not in ids, f"ID dupliqué dans D1 : {row['id']}"
        ids.add(row["id"])
        assert row["split"] in ALLOWED_SPLITS
        assert isinstance(row["code"], str) and row["code"].strip()
        assert isinstance(row["reference_doc"], str) and row["reference_doc"].strip()
        assert isinstance(row["license"], str) and row["license"].strip()
        repos_by_split[row["split"]].add(row["repo"])

    assert not (repos_by_split["train"] & repos_by_split["validation"])
    assert not (repos_by_split["train"] & repos_by_split["test"])
    assert not (repos_by_split["validation"] & repos_by_split["test"])


def test_d2_projects_schema() -> None:
    """Vérifie la structure des projets logiciels complets D2."""
    rows = _load_jsonl(D2_PATH)
    required = {
        "id",
        "project_name",
        "github_url",
        "commit",
        "license",
        "language",
        "framework",
        "folder_structure",
        "readme_original",
        "source_files",
        "split",
    }
    for row in rows:
        missing = required - set(row.keys())
        assert not missing, f"Champs manquants dans D2 ({row.get('id')}): {missing}"
        assert row["github_url"].startswith("https://github.com/")
        assert isinstance(row["folder_structure"], list) and len(row["folder_structure"]) > 0
        assert isinstance(row["source_files"], list)
        assert row["split"] in ALLOWED_SPLITS


def test_d3_api_openapi_schema() -> None:
    """Vérifie les exemples API & OpenAPI de D3."""
    rows = _load_jsonl(D3_PATH)
    required = {
        "id",
        "repo",
        "commit",
        "license",
        "framework",
        "file_path",
        "endpoint_path",
        "http_methods",
        "parameters",
        "responses",
        "code",
        "reference_openapi",
        "split",
    }
    splits_seen = set()
    for row in rows:
        missing = required - set(row.keys())
        assert not missing, f"Champs manquants dans D3 ({row.get('id')}): {missing}"
        assert row["framework"] in {"FastAPI", "Flask"}
        assert isinstance(row["http_methods"], list) and len(row["http_methods"]) >= 1
        assert "openapi" in row["reference_openapi"]
        assert "paths" in row["reference_openapi"]
        assert row["split"] in ALLOWED_SPLITS
        splits_seen.add(row["split"])
    assert splits_seen == ALLOWED_SPLITS


def test_d4_discrepancies_labels_and_synthetic_tagging() -> None:
    """Vérifie les 4 labels obligatoires et le marquage explicite des données synthétiques dans D4."""
    rows = _load_jsonl(D4_PATH)
    required = {
        "id",
        "repo",
        "commit",
        "license",
        "file_path",
        "symbol",
        "code",
        "documentation",
        "discrepancy_type",
        "explanation",
        "label",
        "split",
        "is_synthetic",
    }
    labels_seen = set()
    for row in rows:
        missing = required - set(row.keys())
        assert not missing, f"Champs manquants dans D4 ({row.get('id')}): {missing}"
        assert row["label"] in ALLOWED_D4_LABELS
        assert row["discrepancy_type"] == row["label"]
        assert isinstance(row["is_synthetic"], bool)
        if row["label"] == "coherent":
            assert row["is_synthetic"] is False
        else:
            assert row["is_synthetic"] is True
        labels_seen.add(row["label"])
    assert labels_seen == ALLOWED_D4_LABELS


def test_d5_independent_holdout_test_set() -> None:
    """Vérifie que D5 est exclusivement composé d'exemples test indépendants de train/validation."""
    d1_non_test_repos = {
        r["repo"] for r in _load_jsonl(D1_PATH) if r["split"] in {"train", "validation"}
    }
    d3_non_test_repos = {
        r["repo"] for r in _load_jsonl(D3_PATH) if r["split"] in {"train", "validation"}
    }
    non_test_repos = d1_non_test_repos | d3_non_test_repos

    d5_rows = _load_jsonl(D5_PATH)
    for row in d5_rows:
        assert row["split"] == "test"
        assert row["dataset_role"] == "independent_holdout_test"
        assert row["repo"] not in non_test_repos, (
            f"Fuite détectée dans D5 : le dépôt {row['repo']} est présent dans train/validation"
        )
