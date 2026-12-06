"""Dataset Manager backend: browse, filter, import, export, validate and rebuild DocuAgent-CodeDoc."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import threading
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import ROOT_DIR, get_settings

STAGES = {
    "verified": "processed/validated.jsonl",
    "train": "splits/train.jsonl",
    "validation": "splits/validation.jsonl",
    "test": "splits/test.jsonl",
    "raw": "raw/codedoc_raw.jsonl",
    "rejected": "processed/validation_rejected.jsonl",
    "duplicates": "processed/duplicates.jsonl",
}
REQUIRED = ("instruction", "input", "output", "task_type", "language")
TASK_TYPES = {"function_documentation", "class_documentation", "module_documentation", "api_documentation",
              "readme_generation", "architecture_explanation", "drift_detection"}
LANGUAGES = {"python", "javascript", "typescript", "java"}


def ddir() -> Path:
    return get_settings().dataset_dir


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _split_of() -> dict[str, str]:
    out = {}
    for s in ("train", "validation", "test"):
        for r in _read(ddir() / STAGES[s]):
            out[r["id"]] = s
    return out


def statistics() -> dict[str, Any]:
    f = ddir() / "reports" / "statistics.json"
    if not f.exists():
        return {"available": False, "message": "No statistics yet — run the pipeline."}
    return {"available": True, **json.loads(f.read_text(encoding="utf-8"))}


def quality_report() -> str:
    f = ddir() / "reports" / "quality_report.md"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def list_examples(stage: str = "verified", task_type: str | None = None, language: str | None = None,
                  source: str | None = None, difficulty: str | None = None, q: str | None = None,
                  page: int = 1, page_size: int = 25) -> dict[str, Any]:
    if stage not in STAGES:
        raise ValueError(f"Unknown stage '{stage}'.")
    rows = _read(ddir() / STAGES[stage])
    split = _split_of() if stage == "verified" else {}

    def keep(r: dict) -> bool:
        if task_type and r.get("task_type") != task_type:
            return False
        if language and r.get("language") != language:
            return False
        if source and r.get("source") != source:
            return False
        if difficulty and r.get("difficulty") != difficulty:
            return False
        if q:
            ql = q.lower()
            return ql in r.get("id", "").lower() or ql in r.get("input", "").lower() or ql in r.get("output", "").lower()
        return True

    rows = [r for r in rows if keep(r)]
    total = len(rows)
    page = max(1, page)
    items = rows[(page - 1) * page_size: page * page_size]
    return {"total": total, "page": page, "page_size": page_size, "stage": stage,
            "items": [{"id": r["id"], "task_type": r["task_type"], "language": r["language"], "framework": r.get("framework"),
                       "difficulty": r.get("difficulty"), "source": r.get("source"), "verified": r.get("verified", False),
                       "split": split.get(r["id"]), "instruction": r["instruction"], "input_preview": r["input"][:240],
                       "rejection_reasons": r.get("rejection_reasons"), "duplicate_of": r.get("duplicate_of")} for r in items]}


def get_example(example_id: str) -> dict | None:
    for stage in ("verified", "rejected", "duplicates", "raw"):
        for r in _read(ddir() / STAGES[stage]):
            if r.get("id") == example_id:
                return {**r, "stage": stage, "split": _split_of().get(example_id)}
    return None


def validate_rows(rows: list[dict]) -> list[dict]:
    """Schema check for user-imported rows (full verification happens in the pipeline)."""
    problems = []
    for i, r in enumerate(rows):
        errs = [f"missing {k}" for k in REQUIRED if not isinstance(r.get(k), str) or not r.get(k).strip()]
        if r.get("task_type") and r["task_type"] not in TASK_TYPES:
            errs.append(f"unknown task_type {r['task_type']}")
        if r.get("language") and r["language"] not in LANGUAGES:
            errs.append(f"unsupported language {r['language']}")
        if not r.get("license"):
            errs.append("missing license")
        if errs:
            problems.append({"row": i + 1, "id": r.get("id"), "errors": errs})
    return problems


def import_jsonl(filename: str, content: bytes) -> dict[str, Any]:
    try:
        text = content.decode("utf-8")
        rows = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSONL: {exc}") from exc
    problems = validate_rows(rows)
    if problems:
        return {"imported": 0, "problems": problems[:100], "message": "Nothing imported: fix the rows listed."}
    target = ddir() / "raw" / "imported"
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    dest = target / f"{Path(filename).stem}_{stamp}.jsonl"
    for i, r in enumerate(rows):
        r.setdefault("id", f"IMP{stamp}-{i + 1:04d}")
        r.setdefault("source", "imported")
        r.setdefault("difficulty", "medium")
        r.setdefault("verified", False)
        r.setdefault("framework", None)
        r.setdefault("group_keys", [f"import:{dest.stem}:{i}"])
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"imported": len(rows), "file": str(dest.relative_to(ROOT_DIR)), "problems": [],
            "message": "Rows stored in dataset/raw/imported. Run the pipeline to clean, deduplicate and verify them."}


def export(fmt: str, split: str) -> tuple[bytes, str, str]:
    base = ddir()
    files: dict[str, Path] = {}
    splits = ["train", "validation", "test"] if split == "all" else [split]
    for s in splits:
        if fmt == "jsonl":
            files[f"{s}.jsonl"] = base / "splits" / f"{s}.jsonl"
        elif fmt == "alpaca":
            files[f"alpaca_{s}.json"] = base / "processed" / "alpaca" / f"{s}.json"
        elif fmt == "sharegpt":
            files[f"sharegpt_{s}.jsonl"] = base / "processed" / "sharegpt" / f"{s}.jsonl"
        else:
            raise ValueError(f"Unknown format '{fmt}'.")
    missing = [str(p) for p in files.values() if not p.exists()]
    if missing:
        raise FileNotFoundError("Export not available yet — run the pipeline. Missing: " + ", ".join(missing))
    if len(files) == 1:
        name, path = next(iter(files.items()))
        return path.read_bytes(), name, "application/json"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, path in files.items():
            zf.write(path, name)
        for extra in ("reports/quality_report.md", "reports/statistics.json", "README.md"):
            if (base / extra).exists():
                zf.write(base / extra, extra.split("/")[-1])
    return buf.getvalue(), f"docuagent_codedoc_{fmt}.zip", "application/zip"


class PipelineRunner:
    """Runs dataset/scripts/run_pipeline.py in a subprocess (it never executes user project code)."""

    def __init__(self) -> None:
        self.state: dict[str, Any] = {"running": False, "log": []}
        self._lock = threading.Lock()

    def start(self, skip_generate: bool) -> dict:
        with self._lock:
            if self.state.get("running"):
                raise RuntimeError("The dataset pipeline is already running.")
            self.state = {"running": True, "started_at": _now(), "log": [], "returncode": None, "skip_generate": skip_generate}
        cmd = [sys.executable, "-m", "dataset.scripts.run_pipeline"] + (["--skip-generate"] if skip_generate else [])
        threading.Thread(target=self._run, args=(cmd,), daemon=True).start()
        return self.public()

    def _run(self, cmd: list[str]) -> None:
        try:
            proc = subprocess.Popen(cmd, cwd=ROOT_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                    encoding="utf-8", errors="replace", env={**_env(), "PYTHONIOENCODING": "utf-8"})
            assert proc.stdout
            for line in proc.stdout:
                self.state["log"].append(line.rstrip())
                del self.state["log"][:-400]
            self.state["returncode"] = proc.wait()
        except Exception as exc:
            self.state["log"].append(f"ERROR: {exc}")
            self.state["returncode"] = -1
        finally:
            self.state["running"] = False
            self.state["finished_at"] = _now()

    def public(self) -> dict:
        return {k: v for k, v in self.state.items()}


def _env() -> dict:
    import os

    return dict(os.environ)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


pipeline_runner = PipelineRunner()


def counts_by(rows: list[dict], key: str) -> dict:
    return dict(Counter(r.get(key) for r in rows))
