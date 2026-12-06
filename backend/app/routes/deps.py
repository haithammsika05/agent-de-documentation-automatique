"""Shared route helpers."""

from __future__ import annotations

from fastapi import HTTPException

from app.services.project_service import ProjectNotFound, get_project


def project_or_404(db, project_id: str):
    try:
        return get_project(db, project_id)
    except ProjectNotFound:
        raise HTTPException(404, f"Project '{project_id}' not found.") from None
