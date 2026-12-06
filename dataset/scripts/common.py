"""Shared helpers for the DocuAgent-CodeDoc pipeline."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "dataset"
RAW = DATASET / "raw" / "codedoc_raw.jsonl"
PROCESSED = DATASET / "processed"
SPLITS = DATASET / "splits"
REPORTS = DATASET / "reports"
EVALUATION = DATASET / "evaluation"

for p in (str(ROOT / "backend"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

TASK_TYPES = {"function_documentation", "class_documentation", "module_documentation", "api_documentation",
              "readme_generation", "architecture_explanation", "drift_detection"}
CATEGORY = {"function_documentation": "functions", "class_documentation": "classes_modules", "module_documentation": "classes_modules",
            "api_documentation": "api", "readme_generation": "readme", "architecture_explanation": "architecture",
            "drift_detection": "drift"}
LANGUAGES = {"python", "javascript", "typescript", "java"}
DIFFICULTIES = {"easy", "medium", "hard"}
SOURCES = {"github", "synthetic", "imported"}
REQUIRED = {"id": str, "task_type": str, "language": str, "instruction": str, "input": str, "output": str,
            "difficulty": str, "source": str, "verified": bool}
ALLOWED_LICENSES = {"MIT", "BSD-3-Clause", "Apache-2.0", "BSD-2-Clause", "ISC", "MIT (DocuAgent synthetic)"}
SYSTEM_PROMPT = ("You are DocuAgent, an assistant specialised in technical documentation of source code. "
                 "Document only what is visible in the code; write 'unknown' when a fact cannot be deduced.")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            rows.append(json.loads(ln))
    return rows


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    return n


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
