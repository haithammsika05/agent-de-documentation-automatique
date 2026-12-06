"""Project import (ZIP), storage, analysis and deletion."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.engine import CodeAnalyzer
from app.core.config import get_settings
from app.core.security import UnsafeArchiveError, safe_extract_zip, strip_single_root
from app.database.models import Analysis, DriftReport, Project
from app.services.drift_detector import run_drift_detection
from app.services.history import log_event


class ProjectNotFound(KeyError):
    pass


def project_dir(project_id: str) -> Path:
    return get_settings().projects_dir / project_id


def import_zip(db: Session, filename: str, content: bytes, name: str | None = None) -> Project:
    s = get_settings()
    if not filename.lower().endswith(".zip"):
        raise UnsafeArchiveError("Only .zip archives are accepted.")
    if len(content) > s.max_upload_mb * 1024 * 1024:
        raise UnsafeArchiveError(f"Archive exceeds {s.max_upload_mb} MB.")
    pid = uuid.uuid4().hex[:12]
    base = project_dir(pid)
    extract_to = base / "source"
    archive = base / "upload.zip"
    base.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(content)
    try:
        safe_extract_zip(archive, extract_to)
    except Exception:
        shutil.rmtree(base, ignore_errors=True)
        raise
    finally:
        archive.unlink(missing_ok=True)
    root = strip_single_root(extract_to)
    proj = Project(id=pid, name=(name or Path(filename).stem or pid)[:200], source_type="zip", root_path=str(root))
    db.add(proj)
    db.commit()
    log_event(db, "import", f"Project '{proj.name}' imported from {filename}", pid)
    return proj


def import_local_folder(db: Session, folder: Path, name: str | None = None) -> Project:
    """Register a copy of a local folder (used for demos/tests). The copy is analysed, never executed."""
    folder = folder.resolve()
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    pid = uuid.uuid4().hex[:12]
    dest = project_dir(pid) / "source" / folder.name
    shutil.copytree(folder, dest, ignore=shutil.ignore_patterns("node_modules", ".git", ".venv", "__pycache__"))
    proj = Project(id=pid, name=name or folder.name, source_type="local", root_path=str(dest))
    db.add(proj)
    db.commit()
    log_event(db, "import", f"Project '{proj.name}' imported from local folder", pid)
    return proj


def get_project(db: Session, project_id: str) -> Project:
    proj = db.get(Project, project_id)
    if proj is None:
        raise ProjectNotFound(project_id)
    return proj


def list_projects(db: Session) -> list[Project]:
    return list(db.scalars(select(Project).order_by(Project.created_at.desc())))


def delete_project(db: Session, project_id: str) -> None:
    from app.services.watcher import watcher_manager

    proj = get_project(db, project_id)
    watcher_manager.stop(project_id)
    name = proj.name
    db.delete(proj)
    db.commit()
    shutil.rmtree(project_dir(project_id), ignore_errors=True)
    shutil.rmtree(get_settings().output_dir / project_id, ignore_errors=True)
    log_event(db, "delete", f"Project '{name}' deleted", project_id)


def latest_analysis(db: Session, project_id: str) -> Analysis | None:
    return db.scalars(select(Analysis).where(Analysis.project_id == project_id).order_by(Analysis.id.desc()).limit(1)).first()


def latest_drift(db: Session, project_id: str) -> DriftReport | None:
    return db.scalars(select(DriftReport).where(DriftReport.project_id == project_id).order_by(DriftReport.id.desc()).limit(1)).first()


def analyze_project(db: Session, project_id: str, trigger: str = "manual", changed_files: list[str] | None = None) -> tuple[Analysis, DriftReport]:
    s = get_settings()
    proj = get_project(db, project_id)
    previous = latest_analysis(db, project_id)
    result = CodeAnalyzer(max_files=s.max_files_per_project, max_file_kb=s.max_file_kb).analyze(Path(proj.root_path))
    analysis = Analysis(project_id=project_id, duration_sec=result["duration_sec"], summary=result["summary"], result=result)
    db.add(analysis)
    drift = run_drift_detection(result, previous.result if previous else None)
    report = DriftReport(project_id=project_id, trigger=trigger, changed_files=changed_files or [], issues=drift["issues"], score=drift["score"])
    db.add(report)
    proj.status = "analyzed"
    proj.file_count = result["summary"]["files"]
    proj.languages = result["languages"]
    db.commit()
    log_event(db, "analysis", f"Analysis of '{proj.name}': {result['summary']['functions']} functions, "
              f"{result['summary']['endpoints']} endpoints, {drift['total']} drift issue(s)", project_id,
              {"summary": result["summary"], "trigger": trigger, "changed_files": changed_files or [], "drift_score": drift["score"]})
    return analysis, report
