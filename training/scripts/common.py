"""Shared helpers for the training scripts (config, paths, status file)."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
TRAINING = ROOT / "training"
CONFIG_FILE = TRAINING / "config" / "training_config.yaml"
LOGS = TRAINING / "logs"
STATUS_FILE = LOGS / "status.json"
LOG_FILE = LOGS / "train_log.jsonl"
SYSTEM_PROMPT = ("You are DocuAgent, an assistant specialised in technical documentation of source code. "
                 "Document only what is visible in the code; write 'unknown' when a fact cannot be deduced.")


def load_config(path: Path = CONFIG_FILE) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_status(reset: bool = False, **fields: Any) -> dict:
    """Update training/logs/status.json; ``reset=True`` starts a new run record (no stale fields)."""
    LOGS.mkdir(parents=True, exist_ok=True)
    current = {} if reset else read_status()
    current.update(fields, updated_at=now())
    STATUS_FILE.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return current


def read_status() -> dict:
    if STATUS_FILE.exists():
        try:
            return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def log(event: str, **fields: Any) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": now(), "event": event, **fields}) + "\n")
    print(f"[{event}] " + " ".join(f"{k}={v}" for k, v in fields.items()), file=sys.stderr, flush=True)
