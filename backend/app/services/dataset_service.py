"""Dataset backend: CodeSearchNet-Python (khemprogrammer/code-search-net-python) status, verification,
statistics, browsing, and download / preprocessing jobs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import ROOT_DIR, get_settings

SPLITS = ("train", "validation", "test")


def _ensure_path() -> None:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))


def config() -> dict[str, Any]:
    _ensure_path()
    from training.scripts.common import load_config

    return load_config(get_settings().training_config)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except json.JSONDecodeError:
        return None


def raw_dir() -> Path:
    return ROOT_DIR / config()["dataset"]["raw_dir"]


def processed_dir() -> Path:
    return ROOT_DIR / config()["dataset"]["processed_dir"]


def _inspect_raw(cfg: dict[str, Any]) -> dict[str, Any]:
    _ensure_path()
    from training.scripts.download_dataset import DownloadError, parquet_files, validate_files

    folder = raw_dir()
    man = _read_json(folder / "download_manifest.json")
    if not folder.exists() or not parquet_files(folder):
        return {"downloaded": False, "rows": None, "size_bytes": None, "downloaded_at": None, "columns": [],
                "error": f"Le dataset brut n'est pas téléchargé dans {folder}."}
    try:
        rep = validate_files(folder, check_content=True)
    except DownloadError as exc:
        return {"downloaded": False, "rows": 0, "size_bytes": 0, "downloaded_at": man.get("downloaded_at") if man else None,
                "columns": [], "error": str(exc)}
    size_bytes = sum(f["size"] for f in rep["files"])
    err = "; ".join(rep["problems"]) if rep["problems"] else None
    return {"downloaded": rep["valid"], "rows": rep["rows"], "size_bytes": size_bytes,
            "downloaded_at": man.get("downloaded_at") if man else None, "columns": rep["columns"], "error": err}


def _inspect_processed(cfg: dict[str, Any]) -> dict[str, Any]:
    import pyarrow.parquet as pq

    pdir = processed_dir()
    proc = _read_json(pdir / "manifest.json")
    counts: dict[str, int] = {}
    columns: list[str] = []
    errors: list[str] = []
    for s in SPLITS:
        p = pdir / f"{s}.parquet"
        if not p.exists():
            counts[s] = 0
            errors.append(f"Fichier prétraité manquant : {p.name}")
            continue
        if p.stat().st_size == 0:
            counts[s] = 0
            errors.append(f"Fichier prétraité vide (0 octet) : {p.name}")
            continue
        try:
            pf = pq.ParquetFile(p)
        except Exception as exc:
            counts[s] = 0
            errors.append(f"{p.name} illisible : {exc}")
            continue
        cols = list(pf.schema_arrow.names)
        if not columns:
            columns = cols
        rows = int(pf.metadata.num_rows)
        counts[s] = rows
        if rows <= 0:
            errors.append(f"{p.name} contient 0 ligne (uniquement les en-têtes : {cols}).")
            continue
        col_set = set(cols)
        if "code" not in col_set or ("summary" not in col_set and "target" not in col_set):
            errors.append(f"{p.name} ne contient pas les colonnes attendues ('code' et 'summary'). Colonnes : {cols}")
            continue
        desc_col = "summary" if "summary" in col_set else "target"
        try:
            batch = next(pf.iter_batches(batch_size=32, columns=["code", desc_col]))
            sample = batch.to_pylist()
            if not any(isinstance(r.get("code"), str) and r["code"].strip()
                       and isinstance(r.get(desc_col), str) and r[desc_col].strip() for r in sample):
                errors.append(f"{p.name} ne contient que des valeurs vides ou nulles.")
        except StopIteration:
            errors.append(f"{p.name} ne contient aucune ligne exploitable.")

    all_non_empty = all(counts.get(s, 0) > 0 for s in SPLITS)
    valid = all_non_empty and not errors
    return {"processed": all_non_empty, "valid": valid, "counts": counts if any(counts.values()) else None,
            "columns": columns, "processed_at": proc.get("created_at") if proc else None, "errors": errors}


def statistics() -> dict[str, Any]:
    cfg = config()
    proc_info = _inspect_processed(cfg)
    if not proc_info["processed"]:
        return {"available": False, "message": "No valid processed dataset on disk: download and preprocess the dataset."}
    stats = _read_json(get_settings().reports_dir / "dataset_statistics.json")
    if not stats:
        counts = proc_info["counts"] or {}
        return {"available": True, "total_examples": sum(counts.values()), "train_examples": counts.get("train", 0),
                "validation_examples": counts.get("validation", 0), "test_examples": counts.get("test", 0),
                "invalid_samples": 0, "duplicates_removed": 0, "columns": proc_info["columns"]}
    return {"available": True, **stats}


def status() -> dict[str, Any]:
    cfg = config()
    raw_info = _inspect_raw(cfg)
    proc_info = _inspect_processed(cfg)
    stats = statistics()
    errors: list[str] = []
    if raw_info.get("error"):
        errors.append(raw_info["error"])
    errors.extend(proc_info["errors"])
    job_info = pipeline_runner.public()
    if job_info.get("error"):
        errors.append(job_info["error"])

    return {
        "name": cfg["dataset"]["hf_id"],
        "url": f"https://huggingface.co/datasets/{cfg['dataset']['hf_id']}",
        "downloaded": raw_info["downloaded"],
        "raw_rows": raw_info["rows"],
        "raw_size_bytes": raw_info["size_bytes"],
        "downloaded_at": raw_info["downloaded_at"],
        "raw_columns": raw_info["columns"],
        "processed": proc_info["processed"],
        "valid": proc_info["valid"],
        "counts": proc_info["counts"],
        "columns": proc_info["columns"],
        "processed_at": proc_info["processed_at"],
        "errors": errors,
        "statistics": stats if stats.get("available") else None,
        "job": job_info,
    }


def verify() -> dict[str, Any]:
    _ensure_path()
    from training.scripts.diagnose_dataset import diagnose

    return diagnose(config(), sample_count=5)


def list_examples(split: str = "train", q: str | None = None, page: int = 1, page_size: int = 25) -> dict[str, Any]:
    import pyarrow.parquet as pq

    if split not in SPLITS:
        raise ValueError(f"Unknown split '{split}'.")
    f = processed_dir() / f"{split}.parquet"
    if not f.exists():
        raise FileNotFoundError("The dataset has not been preprocessed yet.")
    pf = pq.ParquetFile(f)
    total_rows = int(pf.metadata.num_rows)
    if total_rows <= 0:
        raise ValueError(f"Le split '{split}' est vide (0 ligne, uniquement les en-têtes).")
    avail = set(pf.schema_arrow.names)
    want = [c for c in ("id", "repo", "path", "func_name", "url", "code", "summary", "target", "target_source") if c in avail]
    page = max(1, page)
    start = (page - 1) * page_size
    end = start + page_size

    if not q:
        items: list[dict[str, Any]] = []
        pos = 0
        for batch in pf.iter_batches(batch_size=max(256, page_size * 4), columns=want):
            n = batch.num_rows
            if pos + n <= start:
                pos += n
                continue
            lo = max(0, start - pos)
            hi = min(n, end - pos)
            if hi > lo:
                items.extend(batch.slice(lo, hi - lo).to_pylist())
            pos += n
            if pos >= end:
                break
        total = total_rows
    else:
        ql = q.lower()
        matches: list[dict[str, Any]] = []
        for batch in pf.iter_batches(batch_size=8192, columns=want):
            for r in batch.to_pylist():
                desc = r.get("summary") or r.get("target") or ""
                if (
                    ql in (r.get("func_name") or "").lower()
                    or ql in (r.get("repo") or "").lower()
                    or ql in desc.lower()
                ):
                    matches.append(r)
        total = len(matches)
        items = matches[start:end]

    normalized = []
    for r in items:
        desc = r.get("summary") or r.get("target") or ""
        normalized.append({**r, "summary": desc, "target": r.get("target") or desc, "code": (r.get("code") or "")[:1500]})
    return {"total": total, "page": page, "page_size": page_size, "split": split, "items": normalized}


class PipelineRunner:
    """Runs the download or preprocessing script in a subprocess and keeps its last output lines."""

    STEPS = {"download": ["training.scripts.download_dataset"], "preprocess": ["training.scripts.preprocess"],
             "all": ["training.scripts.download_dataset", "training.scripts.preprocess"]}

    def __init__(self) -> None:
        self.state: dict[str, Any] = {"running": False, "log": [], "error": None}
        self._lock = threading.Lock()

    def start(self, step: str, force: bool = False) -> dict:
        if step not in self.STEPS:
            raise ValueError(f"Unknown step '{step}'.")
        with self._lock:
            if self.state.get("running"):
                raise RuntimeError("A dataset job is already running.")
            self.state = {"running": True, "step": step, "started_at": _now(), "log": [], "returncode": None, "error": None}
        threading.Thread(target=self._run, args=(self.STEPS[step], force), daemon=True).start()
        return self.public()

    def _run(self, modules: list[str], force: bool) -> None:
        try:
            for mod in modules:
                cmd = [sys.executable, "-m", mod] + (["--force"] if force else [])
                proc = subprocess.Popen(cmd, cwd=ROOT_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                        encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
                assert proc.stdout
                for line in proc.stdout:
                    for part in line.replace("\r", "\n").split("\n"):
                        if part.strip():
                            self.state["log"].append(part.rstrip())
                    del self.state["log"][:-300]
                rc = proc.wait()
                self.state["returncode"] = rc
                if rc != 0:
                    err_lines = [ln for ln in self.state["log"] if "error" in ln.lower() or "traceback" in ln.lower()]
                    tail = err_lines[-1] if err_lines else (self.state["log"][-1] if self.state["log"] else f"Code {rc}")
                    self.state["error"] = f"Échec de {mod} (code {rc}) : {tail}"
                    break
        except Exception as exc:
            self.state["log"].append(f"ERROR: {exc}")
            self.state["error"] = str(exc)
            self.state["returncode"] = -1
        finally:
            self.state["running"] = False
            self.state["finished_at"] = _now()

    def public(self) -> dict:
        return {k: (v[-80:] if k == "log" else v) for k, v in self.state.items()}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


pipeline_runner = PipelineRunner()
