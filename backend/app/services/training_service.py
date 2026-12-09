"""Training backend: configuration, resource check, training / evaluation subprocesses, progress, loss history,
checkpoints and the status of the base / fine-tuned models."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import yaml

from app.core.config import ROOT_DIR, get_settings

EDITABLE = {"training", "lora", "evaluation", "prompt"}
BASE_MODELS = ["Qwen/Qwen2.5-Coder-0.5B-Instruct", "Qwen/Qwen2.5-Coder-1.5B-Instruct", "Qwen/Qwen2.5-Coder-3B-Instruct"]


def _ensure_path() -> None:
    if str(ROOT_DIR) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR))


def tdir() -> Path:
    return get_settings().training_dir


def config_path() -> Path:
    return get_settings().training_config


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
        raise ValueError(f"Unknown or read-only configuration keys: {sorted(unknown)}")
    cfg = _merge(read_config(), updates)
    t = cfg["training"]
    if not (0 < float(t["learning_rate"]) < 0.01):
        raise ValueError("learning_rate must be between 0 and 0.01")
    if int(t["epochs"]) < 1 or int(t["per_device_batch_size"]) < 1 or int(t["gradient_accumulation_steps"]) < 1:
        raise ValueError("epochs, batch size and gradient accumulation must be >= 1")
    if t["max_train_samples"] is not None and int(t["max_train_samples"]) < 8:
        raise ValueError("max_train_samples must be >= 8 or null (full training split)")
    if int(cfg["lora"]["r"]) not in {4, 8, 16, 32, 64, 128}:
        raise ValueError("lora.r must be one of 4, 8, 16, 32, 64, 128")
    if t.get("device", "auto") not in {"auto", "cpu", "cuda"}:
        raise ValueError("training.device must be auto|cpu|cuda")
    config_path().write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return cfg


def resources() -> dict[str, Any]:
    _ensure_path()
    from training.scripts.check_resources import check

    return check(read_config())


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    except json.JSONDecodeError:
        return None


ACTIVE_STATES = {"loading", "evaluating_base", "training", "validating"}


def _pid_alive(pid: Any) -> bool:
    if not isinstance(pid, int):
        return False
    try:
        import psutil

        return psutil.pid_exists(pid) and "python" in psutil.Process(pid).name().lower()
    except Exception:
        return False


def status() -> dict[str, Any]:
    st = _read_json(tdir() / "logs" / "status.json") or {"state": "never_run", "trained": False}
    running = job.running()
    if not running and st.get("state") in ACTIVE_STATES:
        # started from the command line, or by a previous backend process: check the recorded PID
        running = _pid_alive(st.get("pid"))
        if not running:
            st["state"] = "interrupted"  # the process ended without writing a final state (stopped / crashed)
    st["process_running"] = running
    return st


def loss_history() -> list[dict]:
    """Loss curve of the current / last run (falls back to reports/training_loss.csv)."""
    st = _read_json(tdir() / "logs" / "status.json") or {}
    candidates = [Path(st["run_dir"]) / "loss_history.csv"] if st.get("run_dir") else []
    candidates.append(get_settings().reports_dir / "training_loss.csv")
    f = next((c for c in candidates if c.exists()), None)
    if f is None:
        return []
    out = []
    with f.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out.append({k: (v if k == "time" else (float(v) if v else None)) for k, v in row.items()})
    return out


def logs(tail: int = 200) -> list[dict]:
    f = tdir() / "logs" / "train_log.jsonl"
    if not f.exists():
        return []
    out = []
    for ln in f.read_text(encoding="utf-8").splitlines()[-tail:]:
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            out.append({"event": "raw", "line": ln})
    return out


def checkpoints() -> list[dict]:
    root = ROOT_DIR / read_config()["training"]["checkpoints_dir"]
    out = []
    if root.exists():
        for summ in sorted(root.glob("*/run_summary.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            s = _read_json(summ) or {}
            v = _read_json(summ.parent / "validation.json") or {}
            out.append({"run_id": summ.parent.name, "path": summ.parent.relative_to(ROOT_DIR).as_posix(),
                        "created_at": s.get("created_at"), "train_examples": s.get("train_examples"),
                        "epochs": s.get("epochs"), "train_loss": s.get("train_loss"), "base_eval_loss": s.get("base_eval_loss"),
                        "finetuned_eval_loss": s.get("finetuned_eval_loss"), "valid": v.get("valid"), "promoted": v.get("promoted")})
    return out


def models_status() -> dict[str, Any]:
    cfg = read_config()
    base = ROOT_DIR / cfg["model"]["base_dir"]
    ft = ROOT_DIR / cfg["model"]["finetuned_dir"]
    return {"base": {"name": cfg["model"]["base"], "path": base.relative_to(ROOT_DIR).as_posix(),
                     "available": (base / "config.json").exists() and any(base.glob("*.safetensors"))},
            "finetuned": {"path": ft.relative_to(ROOT_DIR).as_posix(),
                          "available": (ft / "adapter_config.json").exists() and (ft / "model_card.json").exists(),
                          "model_card": _read_json(ft / "model_card.json")}}


class ScriptJob:
    """Runs one training/evaluation script at a time in a subprocess."""

    def __init__(self, module: str) -> None:
        self.module = module
        self.proc: subprocess.Popen | None = None
        self.output: list[str] = []
        self._lock = threading.Lock()

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _spawn(self, args: list[str]) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, "-m", self.module, *args], cwd=ROOT_DIR, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                env={**os.environ, "PYTHONIOENCODING": "utf-8"})

    def launch(self, args: list[str]) -> dict:
        with self._lock:
            if self.running() or job.running() or eval_job.running() or status()["process_running"]:
                raise RuntimeError("A training or evaluation process is already running.")
            self.output = []
            self.proc = self._spawn(args)
            threading.Thread(target=self._pump, daemon=True).start()
            return {"started": True, "pid": self.proc.pid, "args": args}

    def _pump(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            for part in line.replace("\r", "\n").split("\n"):
                if part.strip():
                    self.output.append(part.rstrip())
            del self.output[:-500]

    def stop(self) -> dict:
        if not self.running():
            return {"stopped": False, "message": "No process is running."}
        assert self.proc
        self.proc.terminate()
        return {"stopped": True}


class TrainingJob(ScriptJob):
    def __init__(self) -> None:
        super().__init__("training.scripts.train")

    def start(self, dry_run: bool, max_samples: int | None = None, full: bool = False, epochs: int | None = None) -> dict:
        args = ["--dry-run"] if dry_run else []
        if full:
            args.append("--full")
        elif max_samples:
            args += ["--max-samples", str(max_samples)]
        if epochs:
            args += ["--epochs", str(epochs)]
        if not dry_run:
            res = resources()
            if not res["can_train"]:
                return {"started": False, "refused": True, "blockers": res["blockers"], "alternatives": res["alternatives"]}
        return {**self.launch(args), "dry_run": dry_run}

    def stop(self) -> dict:
        if self.running():
            return super().stop()
        st = status()
        if st["process_running"] and _pid_alive(st.get("pid")):  # training launched from the command line
            import psutil

            psutil.Process(st["pid"]).terminate()
            return {"stopped": True, "pid": st["pid"]}
        return {"stopped": False, "message": "No process is running."}


job = TrainingJob()
eval_job = ScriptJob("training.scripts.evaluate")


def modelfile() -> dict[str, Any]:
    f = get_settings().models_dir / "Modelfile"
    return {"exists": f.exists(), "content": f.read_text(encoding="utf-8") if f.exists() else None, "path": str(f)}
