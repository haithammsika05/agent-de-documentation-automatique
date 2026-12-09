"""Shared helpers for the dataset / training scripts (config, paths, status file, logging)."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
TRAINING = ROOT / "training"
CONFIG_FILE = TRAINING / "config.yaml"
LOGS = TRAINING / "logs"
STATUS_FILE = LOGS / "status.json"
LOG_FILE = LOGS / "train_log.jsonl"
REPORTS = ROOT / "reports"
SPLITS = ("train", "validation", "test")


def load_config(path: Path | None = None) -> dict[str, Any]:
    return yaml.safe_load((path or CONFIG_FILE).read_text(encoding="utf-8"))


def resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")


def write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(path)
    return path


def read_json(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def write_status(reset: bool = False, **fields: Any) -> dict:
    """Update training/logs/status.json; ``reset=True`` starts a new run record (no stale fields)."""
    current = {} if reset else read_status()
    current.update(fields, updated_at=now())
    write_json(STATUS_FILE, current)
    return current


def read_status() -> dict:
    return read_json(STATUS_FILE) or {}


def log(event: str, **fields: Any) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": now(), "event": event, **fields}, default=str) + "\n")
    print(f"[{event}] " + " ".join(f"{k}={v}" for k, v in fields.items()), file=sys.stderr, flush=True)
