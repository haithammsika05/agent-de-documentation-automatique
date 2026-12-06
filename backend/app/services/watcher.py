"""Automatic monitoring with Watchdog.

When a *source* file changes: identify it, re-analyse, detect impacted documentation, compare with the
previous analysis, regenerate a static documentation proposal (never auto-applied) and log history.
Generated files, docs and ignored folders are excluded, so writing documentation never re-triggers the watcher.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from app.analyzers.scanner import IGNORED_DIRS, LANGUAGE_BY_EXT

logger = logging.getLogger(__name__)
DEBOUNCE_SEC = 1.5


def is_relevant(path: Path, root: Path) -> bool:
    try:
        rel = path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    if any(part in IGNORED_DIRS or part.startswith(".") for part in rel.parts[:-1]):
        return False
    return path.suffix.lower() in LANGUAGE_BY_EXT


def impacted_documents(changed: list[str], analysis: dict) -> list[str]:
    impacted = {"FUNCTIONS.md", "CLASSES.md", "MODULES.md"}
    ep_files = {e["file"] for e in analysis.get("endpoints", [])}
    if any(c in ep_files for c in changed):
        impacted |= {"API.md", "openapi.json", "openapi.yaml", "README.md"}
    if any(e["source"] in changed or e["target"] in changed for e in analysis.get("dependencies", {}).get("internal_edges", [])):
        impacted.add("ARCHITECTURE.md")
    return sorted(impacted)


class _Handler(FileSystemEventHandler):
    def __init__(self, manager: "WatcherManager", project_id: str, root: Path) -> None:
        self.manager, self.project_id, self.root = manager, project_id, root
        self.pending: set[str] = set()
        self.timer: threading.Timer | None = None
        self.lock = threading.Lock()

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory or event.event_type not in {"created", "modified", "deleted", "moved"}:
            return
        paths = [Path(str(event.src_path))]
        if getattr(event, "dest_path", None):
            paths.append(Path(str(event.dest_path)))
        for p in paths:
            if is_relevant(p, self.root):
                with self.lock:
                    self.pending.add(p.resolve().relative_to(self.root.resolve()).as_posix())
                    if self.timer:
                        self.timer.cancel()
                    self.timer = threading.Timer(DEBOUNCE_SEC, self.flush)
                    self.timer.daemon = True
                    self.timer.start()

    def flush(self) -> None:
        with self.lock:
            changed, self.pending = sorted(self.pending), set()
        if changed:
            self.manager.process_changes(self.project_id, changed)


class WatcherManager:
    def __init__(self) -> None:
        self.observers: dict[str, Observer] = {}
        self.events: dict[str, list[dict]] = {}
        self._lock = threading.Lock()

    def is_watching(self, project_id: str) -> bool:
        return project_id in self.observers

    def start(self, project_id: str, root: Path) -> None:
        with self._lock:
            if project_id in self.observers:
                return
            obs = Observer()
            obs.schedule(_Handler(self, project_id, root), str(root), recursive=True)
            obs.daemon = True
            obs.start()
            self.observers[project_id] = obs

    def stop(self, project_id: str) -> None:
        with self._lock:
            obs = self.observers.pop(project_id, None)
        if obs:
            obs.stop()
            obs.join(timeout=3)

    def stop_all(self) -> None:
        for pid in list(self.observers):
            self.stop(pid)

    def process_changes(self, project_id: str, changed: list[str]) -> dict:
        from app.database.session import SessionLocal
        from app.services.documentation_service import generate_documents
        from app.services.history import log_event
        from app.services.project_service import analyze_project

        db = SessionLocal()
        try:
            analysis, report = analyze_project(db, project_id, trigger="watcher", changed_files=changed)
            related = [i for i in report.issues if i.get("file") in changed or i["type"] in {"endpoint_deleted", "parameter_changed", "removed_endpoint", "missing_endpoint"}]
            impacted = impacted_documents(changed, analysis.result)
            proposal = generate_documents(db, project_id, mode="static")
            entry = {"changed_files": changed, "impacted_documents": impacted, "issues": len(related),
                     "drift_score": report.score, "proposal_ready": True, "analysis_id": analysis.id}
            self.events.setdefault(project_id, []).insert(0, entry)
            del self.events[project_id][50:]
            log_event(db, "watcher", f"{len(changed)} file(s) changed: {', '.join(changed[:5])} — documentation update proposed",
                      project_id, {**entry, "documents": [d["filename"] for d in proposal["documents"]]})
            return entry
        except Exception as exc:  # never kill the observer thread
            logger.exception("watcher processing failed")
            return {"error": str(exc)}
        finally:
            db.close()


watcher_manager = WatcherManager()
