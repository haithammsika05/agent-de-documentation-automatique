"""Gestion centralisée de l'état Streamlit et de l'historique réel des analyses."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv

FRONTEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = FRONTEND_DIR.parent
HISTORY_PATH = FRONTEND_DIR / "assets" / "analysis_history.json"

load_dotenv(FRONTEND_DIR / ".env")


def get_default_backend_url() -> str:
    """Retourne l'URL configurée du backend FastAPI."""
    return os.getenv("BACKEND_URL", "http://localhost:8000").rstrip("/")


def load_real_history() -> list[dict[str, Any]]:
    """Charge l'historique réel des analyses sauvegardées (liste vide si aucune)."""
    if not HISTORY_PATH.is_file():
        return []
    try:
        data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_real_history(history: list[dict[str, Any]]) -> None:
    """Sauvegarde l'historique des analyses réelles sur disque."""
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH.write_text(
        json.dumps(history, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def init_session_state() -> None:
    """Initialise les clés de session Streamlit sans aucune donnée fictive."""
    defaults: dict[str, Any] = {
        "lang": "fr",
        "theme": "light",
        "backend_url": get_default_backend_url(),
        "imported_projects": {},
        "current_project_id": None,
        "analysis_results": {},
        "documentation_cache": {},
        "discrepancies_cache": {},
        "rag_history": {},
        "analysis_history": load_real_history(),
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def compute_coverage_rate(statistics: dict[str, Any], discrepancies: list[dict[str, Any]]) -> float | None:
    """Calcule le taux de couverture documentaire réel à partir des éléments et écarts `missing`."""
    total_elements = (
        int(statistics.get("functions", 0))
        + int(statistics.get("classes", 0))
        + int(statistics.get("endpoints", 0))
    )
    if total_elements <= 0:
        return None
    missing_count = sum(
        1
        for d in discrepancies
        if str(d.get("type", "")).lower() == "missing" and d.get("element") != "README.md"
    )
    documented = max(0, total_elements - missing_count)
    return round(100.0 * documented / total_elements, 1)


def record_real_analysis(analysis_payload: dict[str, Any]) -> None:
    """Enregistre une analyse réelle retournée par le backend dans la session et l'historique."""
    project_id = str(analysis_payload.get("project_id", ""))
    if not project_id:
        return

    st.session_state["analysis_results"][project_id] = analysis_payload
    stats = analysis_payload.get("statistics", {})
    discrepancies = analysis_payload.get("discrepancies", [])
    coverage = compute_coverage_rate(stats, discrepancies)

    entry = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "project_id": project_id,
        "project_name": analysis_payload.get("project_name", project_id),
        "status": analysis_payload.get("status", "completed"),
        "processing_time_sec": analysis_payload.get("processing_time_sec", 0.0),
        "files_analyzed": int(stats.get("files_analyzed", 0)),
        "functions": int(stats.get("functions", 0)),
        "classes": int(stats.get("classes", 0)),
        "endpoints": int(stats.get("endpoints", 0)),
        "discrepancies_count": len(discrepancies),
        "coverage_pct": coverage,
    }

    history: list[dict[str, Any]] = st.session_state.get("analysis_history", [])
    history = [h for h in history if h.get("project_id") != project_id]
    history.insert(0, entry)
    st.session_state["analysis_history"] = history
    save_real_history(history)
