"""Evaluation backend: runs training/scripts/evaluate.py (original vs fine-tuned model on the same unseen
CodeSearchNet test samples) and serves the reports it wrote in reports/.  No metric is ever computed here or
invented: the page only shows what the script measured."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.services.training_service import ROOT_DIR, eval_job


def reports_dir() -> Path:
    return get_settings().reports_dir


def latest_report() -> dict[str, Any] | None:
    f = reports_dir() / "evaluation_summary.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
    except json.JSONDecodeError:
        return None


def predictions(limit: int = 50) -> list[dict]:
    f = reports_dir() / "evaluation_predictions.csv"
    if not f.exists():
        return []
    with f.open(encoding="utf-8") as fh:
        return [row for _, row in zip(range(limit), csv.DictReader(fh))]


def markdown_report() -> str:
    f = reports_dir() / "evaluation_report.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def start(num_samples: int | None, ollama_model: str | None, ollama_url: str, skip_loss: bool) -> dict:
    args: list[str] = []
    if num_samples:
        args += ["--num-samples", str(num_samples)]
    if ollama_model:
        args += ["--ollama-model", ollama_model, "--ollama-url", ollama_url]
    if skip_loss:
        args.append("--skip-loss")
    return eval_job.launch(args)


def status() -> dict[str, Any]:
    f = ROOT_DIR / "training" / "logs" / "eval_status.json"
    try:
        st = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"state": "never_run"}
    except json.JSONDecodeError:
        st = {"state": "unknown"}
    return {**st, "process_running": eval_job.running(), "output": eval_job.output[-30:]}
