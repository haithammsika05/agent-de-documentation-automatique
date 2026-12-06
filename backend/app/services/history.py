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


RUNTIME_KEYS = {
    "ollama_base_url": str,
    "ollama_model": str,
    "ollama_finetuned_model": str,
    "generation_mode": str,
    "ollama_timeout_sec": float,
    "max_llm_items": int,
}


def runtime_settings(db: Session) -> dict[str, Any]:
    s = get_settings()
    values: dict[str, Any] = {
        "ollama_base_url": s.ollama_base_url,
        "ollama_model": s.ollama_model,
        "ollama_finetuned_model": s.ollama_finetuned_model,
        "generation_mode": s.generation_mode,
        "ollama_timeout_sec": s.ollama_timeout_sec,
        "max_llm_items": 25,
    }
    for row in db.scalars(select(AppSetting)):
        if row.key in RUNTIME_KEYS:
            try:
                values[row.key] = RUNTIME_KEYS[row.key](row.value)
            except ValueError:
                pass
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
