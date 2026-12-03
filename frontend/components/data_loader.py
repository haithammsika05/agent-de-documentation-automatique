"""Chargeur de données réelles du dataset D1..D5 pour l'interface Streamlit."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_DIR = PROJECT_ROOT / "dataset"
STATS_FILE = DATASET_DIR / "dataset_statistics.json"
DATA_CARD_FILE = DATASET_DIR / "data_card.md"

SUBDATASETS: dict[str, Path] = {
    "D1 — Code & Docstrings": DATASET_DIR / "D1_code_docstrings" / "data.jsonl",
    "D2 — Projets complets": DATASET_DIR / "D2_projects" / "projects.jsonl",
    "D3 — API & OpenAPI": DATASET_DIR / "D3_api_openapi" / "api.jsonl",
    "D4 — Détection des écarts": DATASET_DIR / "D4_anomalies" / "anomalies.jsonl",
    "D5 — Test indépendant": DATASET_DIR / "D5_test" / "test.jsonl",
}


def load_dataset_statistics() -> dict[str, Any] | None:
    """Charge les statistiques réelles depuis `dataset/dataset_statistics.json`."""
    if not STATS_FILE.is_file():
        return None
    try:
        return json.loads(STATS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_subdataset_rows(label: str, limit: int = 100) -> list[dict[str, Any]]:
    """Charge les lignes réelles d'un sous-dataset JSONL."""
    path = SUBDATASETS.get(label)
    if not path or not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rows.append(json.loads(line))
        if len(rows) >= limit:
            break
    return rows


def load_data_card_markdown() -> str:
    """Charge le contenu de `dataset/data_card.md`."""
    if not DATA_CARD_FILE.is_file():
        return ""
    return DATA_CARD_FILE.read_text(encoding="utf-8")
