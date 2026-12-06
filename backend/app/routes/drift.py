"""Drift detection reports and README update proposals."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import DriftReport
from app.database.session import get_db
from app.routes.deps import project_or_404
from app.services import documentation_service as ds
from app.services.project_service import analyze_project, latest_drift

router = APIRouter(prefix="/api/projects/{project_id}/drift", tags=["drift"])


def _out(r: DriftReport) -> dict:
    return {"id": r.id, "created_at": r.created_at, "trigger": r.trigger, "changed_files": r.changed_files,
            "score": r.score, "total": len(r.issues), "by_type": dict(Counter(i["type"] for i in r.issues)),
            "by_severity": dict(Counter(i.get("severity", "info") for i in r.issues)), "issues": r.issues}


@router.get("")
def latest(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    r = latest_drift(db, project_id)
    if r is None:
        raise HTTPException(409, "Project not analysed yet.")
    return _out(r)


@router.get("/history")
def history(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    rows = db.scalars(select(DriftReport).where(DriftReport.project_id == project_id).order_by(DriftReport.id.desc()).limit(50))
    return [{k: v for k, v in _out(r).items() if k != "issues"} for r in rows]


@router.post("/run")
def run(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    _, r = analyze_project(db, project_id, trigger="manual")
    return _out(r)


@router.post("/propose")
def propose(project_id: str, db: Session = Depends(get_db)):
    """Regenerate documentation statically and return the diffs against the files currently in the project."""
    project_or_404(db, project_id)
    try:
        ds.generate_documents(db, project_id, mode="static")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return ds.preview_apply(db, project_id, sorted(ds.APPLICABLE))
