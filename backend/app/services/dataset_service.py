"""Dataset backend: CodeSearchNet-Python (khemprogrammer/code-search-net-python) status, statistics, browsing,
and the download / preprocessing jobs (training/scripts/download_dataset.py and preprocess.py run in a subprocess)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timezone
from functools import lru_cache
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


def statistics() -> dict[str, Any]:
    stats = _read_json(get_settings().reports_dir / "dataset_statistics.json")
    if not stats:
        return {"available": False, "message": "No statistics yet: download and preprocess the dataset."}
    return {"available": True, **stats}


def status() -> dict[str, Any]:
    cfg = config()
    man = _read_json(raw_dir() / "download_manifest.json")
    proc = _read_json(processed_dir() / "manifest.json")
    downloaded = bool(man) and all((raw_dir() / f["path"]).exists() for f in man.get("files", []))
    processed = bool(proc) and all((processed_dir() / f"{s}.parquet").exists() for s in SPLITS)
    stats = statistics()
    return {"name": cfg["dataset"]["hf_id"], "url": f"https://huggingface.co/datasets/{cfg['dataset']['hf_id']}",
            "downloaded": downloaded, "raw_rows": man.get("rows") if man else None,
            "raw_size_bytes": man.get("size_bytes") if man else None, "downloaded_at": man.get("downloaded_at") if man else None,
            "processed": processed, "counts": proc.get("counts") if proc else None,
            "processed_at": proc.get("created_at") if proc else None,
            "statistics": stats if stats.get("available") else None, "job": pipeline_runner.public()}


@lru_cache(maxsize=3)
def _load_split(split: str, mtime: float) -> list[dict]:  # mtime in the key: reloaded after a rebuild
    import pyarrow.parquet as pq

    return pq.read_table(processed_dir() / f"{split}.parquet",
                         columns=["id", "repo", "path", "func_name", "url", "code", "target", "target_source"]).to_pylist()


def list_examples(split: str = "train", q: str | None = None, page: int = 1, page_size: int = 25) -> dict[str, Any]:
    if split not in SPLITS:
        raise ValueError(f"Unknown split '{split}'.")
    f = processed_dir() / f"{split}.parquet"
    if not f.exists():
        raise FileNotFoundError("The dataset has not been preprocessed yet.")
    rows = _load_split(split, f.stat().st_mtime)
    if q:
        ql = q.lower()
        rows = [r for r in rows if ql in r["func_name"].lower() or ql in r["repo"].lower() or ql in r["target"].lower()]
    page = max(1, page)
    items = rows[(page - 1) * page_size: page * page_size]
    return {"total": len(rows), "page": page, "page_size": page_size, "split": split,
            "items": [{**r, "code": r["code"][:1500]} for r in items]}


class PipelineRunner:
    """Runs the download or preprocessing script in a subprocess and keeps its last output lines."""

    STEPS = {"download": ["training.scripts.download_dataset"], "preprocess": ["training.scripts.preprocess"],
             "all": ["training.scripts.download_dataset", "training.scripts.preprocess"]}

    def __init__(self) -> None:
        self.state: dict[str, Any] = {"running": False, "log": []}
        self._lock = threading.Lock()

    def start(self, step: str, force: bool = False) -> dict:
        if step not in self.STEPS:
            raise ValueError(f"Unknown step '{step}'.")
        with self._lock:
            if self.state.get("running"):
                raise RuntimeError("A dataset job is already running.")
            self.state = {"running": True, "step": step, "started_at": _now(), "log": [], "returncode": None}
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
                self.state["returncode"] = proc.wait()
                if self.state["returncode"] != 0:
                    break
        except Exception as exc:
            self.state["log"].append(f"ERROR: {exc}")
            self.state["returncode"] = -1
        finally:
            self.state["running"] = False
            self.state["finished_at"] = _now()

    def public(self) -> dict:
        return {k: (v[-80:] if k == "log" else v) for k, v in self.state.items()}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


pipeline_runner = PipelineRunner()
