"""Health, dashboard aggregates, history and settings."""

from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import GeneratedDocument, HistoryEvent, LLMRun, Project
from app.database.session import get_db
from app.schemas.api import SettingsUpdate
from app.services import dataset_service, evaluation_service, training_service
from app.services.history import log_event, runtime_settings, update_runtime_settings
from app.services.local_model_service import availability as local_availability
from app.services.project_service import latest_analysis, latest_drift
from app.services.watcher import watcher_manager

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health():
    s = get_settings()
    return {"status": "ok", "app": s.app_name, "version": s.app_version}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    rt = runtime_settings(db)
    projects = list(db.scalars(select(Project).order_by(Project.created_at.desc())))
    totals = Counter()
    langs = Counter()
    drift_types = Counter()
    recent = []
    for p in projects:
        a = latest_analysis(db, p.id)
        d = latest_drift(db, p.id)
        if a:
            for k in ("functions", "classes", "endpoints", "modules"):
                totals[k] += a.summary.get(k, 0)
            langs.update(a.summary.get("languages", {}))
        if d:
            totals["drift_issues"] += len(d.issues)
            drift_types.update(i["type"] for i in d.issues)
        recent.append({"id": p.id, "name": p.name, "status": p.status, "doc_score": a.summary.get("doc_score") if a else None,
                       "drift_score": d.score if d else None, "updated_at": p.updated_at})
    docs = db.scalar(select(func.count()).select_from(GeneratedDocument)) or 0
    llm_runs = db.scalar(select(func.count()).select_from(LLMRun)) or 0
    local = local_availability()
    ds = dataset_service.statistics()
    models = training_service.models_status()
    ev = evaluation_service.latest_report()
    tr = training_service.status()
    events = db.scalars(select(HistoryEvent).order_by(HistoryEvent.id.desc()).limit(8))
    return {
        "projects": len(projects), "totals": dict(totals), "documents": docs, "llm_runs": llm_runs,
        "languages": dict(langs), "drift_types": dict(drift_types), "recent_projects": recent[:6],
        "watching": list(watcher_manager.observers),
        "generator": {"mode": rt["generation_mode"], "docgen_available": local["docgen"],
                      "finetuned_available": local["base"] and local["finetuned"], "base_model": local["base_model"]},
        "dataset": {"available": ds.get("available", False), "name": ds.get("dataset"), "total": ds.get("total_examples"),
                    "train": ds.get("train_examples"), "validation": ds.get("validation_examples"), "test": ds.get("test_examples")},
        "training": {"state": tr.get("state"), "trained": tr.get("trained", False),
                     "finetuned_available": models["finetuned"]["available"]},
        "evaluation": {"available": ev is not None, "created_at": ev.get("created_at") if ev else None,
                       "models": {m: v["status"] for m, v in (ev or {}).get("results", {}).items()}},
        "events": [{"kind": e.kind, "message": e.message, "created_at": e.created_at, "project_id": e.project_id} for e in events],
    }


@router.get("/history")
def history(kind: str | None = None, project_id: str | None = None, limit: int = 200, db: Session = Depends(get_db)):
    q = select(HistoryEvent).order_by(HistoryEvent.id.desc()).limit(min(limit, 1000))
    if kind:
        q = q.where(HistoryEvent.kind == kind)
    if project_id:
        q = q.where(HistoryEvent.project_id == project_id)
    names = {p.id: p.name for p in db.scalars(select(Project))}
    return [{"id": e.id, "kind": e.kind, "message": e.message, "details": e.details, "project_id": e.project_id,
             "project_name": names.get(e.project_id), "created_at": e.created_at} for e in db.scalars(q)]


@router.get("/settings")
def get_settings_route(db: Session = Depends(get_db)):
    s = get_settings()
    return {"runtime": runtime_settings(db),
            "static": {"app_version": s.app_version, "max_upload_mb": s.max_upload_mb, "max_files_per_project": s.max_files_per_project,
                       "max_file_kb": s.max_file_kb, "data_dir": str(s.data_dir), "training_config": str(s.training_config),
                       "training_dir": str(s.training_dir), "cors_origins": s.cors_origins}}


@router.put("/settings")
def put_settings(body: SettingsUpdate, db: Session = Depends(get_db)):
    updates = body.model_dump(exclude_none=True)
    rt = update_runtime_settings(db, updates)
    if updates:
        log_event(db, "settings", "Settings updated: " + ", ".join(sorted(updates)))
    return {"runtime": rt}
