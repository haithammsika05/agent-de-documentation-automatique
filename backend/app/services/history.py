"""History log + persisted runtime settings."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import AppSetting, HistoryEvent


def log_event(db: Session, kind: str, message: str, project_id: str | None = None, details: dict | None = None) -> HistoryEvent:
    ev = HistoryEvent(kind=kind, message=message, project_id=project_id, details=details or {})
    db.add(ev)
    db.commit()
    return ev


GENERATION_MODES = {"static", "local_base", "finetuned", "docgen"}

RUNTIME_KEYS = {
    "generation_mode": str,
    "max_llm_items": int,
}


def runtime_settings(db: Session) -> dict[str, Any]:
    s = get_settings()
    values: dict[str, Any] = {
        "generation_mode": s.generation_mode,
        "max_llm_items": 25,
    }
    for row in db.scalars(select(AppSetting)):
        if row.key in RUNTIME_KEYS:
            try:
                values[row.key] = RUNTIME_KEYS[row.key](row.value)
            except ValueError:
                pass
    if values["generation_mode"] not in GENERATION_MODES:  # e.g. the removed "ollama" mode stored by an old version
        values["generation_mode"] = s.generation_mode if s.generation_mode in GENERATION_MODES else "docgen"
    return values


def update_runtime_settings(db: Session, updates: dict[str, Any]) -> dict[str, Any]:
    for key, value in updates.items():
        if key not in RUNTIME_KEYS or value is None:
            continue
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=str(value)))
        else:
            row.value = str(value)
    db.commit()
    return runtime_settings(db)
