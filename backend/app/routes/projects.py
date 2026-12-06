"""Projects: ZIP import, listing, analysis results, source browsing, watcher."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import UnsafeArchiveError
from app.database.session import get_db
from app.routes.deps import project_or_404
from app.schemas.api import ProjectOut
from app.services import project_service as ps
from app.services.history import log_event
from app.services.watcher import watcher_manager

router = APIRouter(prefix="/api/projects", tags=["projects"])


def to_out(db: Session, p) -> ProjectOut:
    a = ps.latest_analysis(db, p.id)
    d = ps.latest_drift(db, p.id)
    out = ProjectOut.model_validate(p)
    out.watching = watcher_manager.is_watching(p.id)
    out.summary = a.summary if a else None
    out.drift_score = d.score if d else None
    out.drift_issues = len(d.issues) if d else None
    return out


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return [to_out(db, p) for p in ps.list_projects(db)]


@router.post("/upload", response_model=ProjectOut, status_code=201)
async def upload(file: UploadFile = File(...), name: str | None = Form(None), analyze: bool = Form(True),
                 db: Session = Depends(get_db)):
    limit = get_settings().max_upload_mb * 1024 * 1024
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"Archive exceeds {get_settings().max_upload_mb} MB.")
    try:
        proj = ps.import_zip(db, file.filename or "upload.zip", content, name)
    except UnsafeArchiveError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # corrupt zip etc.
        raise HTTPException(400, f"Invalid archive: {exc}") from exc
    if analyze:
        ps.analyze_project(db, proj.id)
    return to_out(db, proj)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    return to_out(db, project_or_404(db, project_id))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    ps.delete_project(db, project_id)


@router.post("/{project_id}/analyze")
def analyze(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    a, d = ps.analyze_project(db, project_id)
    return {"analysis_id": a.id, "summary": a.summary, "duration_sec": a.duration_sec, "drift_score": d.score, "drift_issues": len(d.issues)}


def _analysis(db: Session, project_id: str) -> dict:
    project_or_404(db, project_id)
    a = ps.latest_analysis(db, project_id)
    if a is None:
        raise HTTPException(409, "Project not analysed yet.")
    return a.result


@router.get("/{project_id}/analysis")
def analysis(project_id: str, db: Session = Depends(get_db)):
    r = _analysis(db, project_id)
    return {k: v for k, v in r.items() if k != "tree"}


@router.get("/{project_id}/tree")
def tree(project_id: str, db: Session = Depends(get_db)):
    return _analysis(db, project_id).get("tree", {})


@router.get("/{project_id}/modules")
def modules(project_id: str, db: Session = Depends(get_db)):
    return _analysis(db, project_id)["modules"]


@router.get("/{project_id}/dependencies")
def dependencies(project_id: str, db: Session = Depends(get_db)):
    return _analysis(db, project_id)["dependencies"]


@router.get("/{project_id}/file")
def read_file(project_id: str, path: str, db: Session = Depends(get_db)):
    """Return a source file as text (read-only; the code is never executed)."""
    proj = project_or_404(db, project_id)
    root = Path(proj.root_path).resolve()
    target = (root / path).resolve()
    if root not in target.parents and target != root:
        raise HTTPException(400, "Path outside the project.")
    if not target.is_file():
        raise HTTPException(404, "File not found.")
    if target.stat().st_size > get_settings().max_file_kb * 1024 * 4:
        raise HTTPException(413, "File too large to display.")
    return {"path": path, "content": target.read_text(encoding="utf-8", errors="replace")}


@router.post("/{project_id}/watch/start")
def watch_start(project_id: str, db: Session = Depends(get_db)):
    proj = project_or_404(db, project_id)
    watcher_manager.start(project_id, Path(proj.root_path))
    proj.watching = 1
    db.commit()
    log_event(db, "watcher", f"Watching started for '{proj.name}'", project_id)
    return {"watching": True, "root": proj.root_path}


@router.post("/{project_id}/watch/stop")
def watch_stop(project_id: str, db: Session = Depends(get_db)):
    proj = project_or_404(db, project_id)
    watcher_manager.stop(project_id)
    proj.watching = 0
    db.commit()
    log_event(db, "watcher", f"Watching stopped for '{proj.name}'", project_id)
    return {"watching": False}


@router.get("/{project_id}/watch/events")
def watch_events(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return {"watching": watcher_manager.is_watching(project_id), "events": watcher_manager.events.get(project_id, [])}
