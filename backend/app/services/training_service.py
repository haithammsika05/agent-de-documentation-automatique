"""Fine-Tuning page backend: configuration, resource check, dry-run / training subprocess, logs, checkpoints."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from app.core.config import ROOT_DIR, get_settings

EDITABLE = {"base_model", "backend", "method", "data", "lora", "hyperparameters", "requirements", "output"}
BASE_MODELS = ["Qwen/Qwen2.5-Coder-0.5B-Instruct", "Qwen/Qwen2.5-Coder-1.5B-Instruct", "Qwen/Qwen2.5-Coder-3B-Instruct",
               "Qwen/Qwen2.5-Coder-7B-Instruct"]


def tdir() -> Path:
    return get_settings().training_dir


def config_path() -> Path:
    return tdir() / "config" / "training_config.yaml"


def read_config() -> dict[str, Any]:
    return yaml.safe_load(config_path().read_text(encoding="utf-8"))


def _merge(base: dict, upd: dict) -> dict:
    out = dict(base)
    for k, v in upd.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def update_config(updates: dict[str, Any]) -> dict[str, Any]:
    unknown = set(updates) - EDITABLE
    if unknown:
        raise ValueError(f"Unknown configuration keys: {sorted(unknown)}")
    cfg = _merge(read_config(), updates)
    hp = cfg["hyperparameters"]
    if not (0 < float(hp["learning_rate"]) < 0.01):
        raise ValueError("learning_rate must be between 0 and 0.01")
    if int(hp["epochs"]) < 1 or int(hp["per_device_batch_size"]) < 1 or int(hp["gradient_accumulation_steps"]) < 1:
        raise ValueError("epochs, batch size and gradient accumulation must be >= 1")
    if int(cfg["lora"]["r"]) not in {4, 8, 16, 32, 64, 128}:
        raise ValueError("lora.r must be one of 4, 8, 16, 32, 64, 128")
    if cfg["method"] not in {"lora", "qlora"} or cfg["backend"] not in {"auto", "unsloth", "peft"}:
        raise ValueError("method must be lora|qlora and backend auto|unsloth|peft")
    config_path().write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return cfg


def resources() -> dict[str, Any]:
    sys.path.insert(0, str(ROOT_DIR)) if str(ROOT_DIR) not in sys.path else None
    from training.scripts.check_resources import check

    return check(read_config())


def status() -> dict[str, Any]:
    f = tdir() / "logs" / "status.json"
    st = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"state": "never_run", "trained": False}
    st["process_running"] = job.running()
    return st


def logs(tail: int = 200) -> list[dict]:
    f = tdir() / "logs" / "train_log.jsonl"
    if not f.exists():
        return []
    lines = f.read_text(encoding="utf-8").splitlines()[-tail:]
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            out.append({"event": "raw", "line": ln})
    return out


def checkpoints() -> list[dict]:
    root = tdir() / "checkpoints"
    out = []
    if root.exists():
        for d in sorted(p for p in root.rglob("adapter_config.json")):
            folder = d.parent
            size = sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
            out.append({"path": str(folder.relative_to(ROOT_DIR)), "size_mb": round(size / 1024**2, 1),
                        "modified": datetime.fromtimestamp(folder.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")})
    models = get_settings().models_dir
    ggufs = [{"path": str(p.relative_to(ROOT_DIR)), "size_mb": round(p.stat().st_size / 1024**2, 1)} for p in models.glob("*.gguf")] if models.exists() else []
    return out + [{"gguf": True, **g} for g in ggufs]


def prepare_report() -> dict | None:
    f = tdir() / "data" / "prepare_report.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


class TrainingJob:
    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.output: list[str] = []
        self._lock = threading.Lock()

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, dry_run: bool) -> dict:
        with self._lock:
            if self.running():
                raise RuntimeError("A training process is already running.")
            if not dry_run:
                res = resources()
                if not res["can_train"]:
                    return {"started": False, "refused": True, "blockers": res["blockers"], "alternatives": res["alternatives"]}
            cmd = [sys.executable, "-m", "training.scripts.train"] + (["--dry-run"] if dry_run else [])
            self.output = []
            self.proc = subprocess.Popen(cmd, cwd=ROOT_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                         encoding="utf-8", errors="replace")
            threading.Thread(target=self._pump, daemon=True).start()
            return {"started": True, "dry_run": dry_run, "pid": self.proc.pid}

    def _pump(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            self.output.append(line.rstrip())
            del self.output[:-500]

    def stop(self) -> dict:
        if not self.running():
            return {"stopped": False, "message": "No training process is running."}
        assert self.proc
        self.proc.terminate()
        return {"stopped": True}


job = TrainingJob()


def modelfile() -> dict[str, Any]:
    f = get_settings().models_dir / "Modelfile"
    return {"exists": f.exists(), "content": f.read_text(encoding="utf-8") if f.exists() else None, "path": str(f)}
