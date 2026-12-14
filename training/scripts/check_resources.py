"""Check the hardware and software required before any fine-tuning run (CPU or CUDA).

Prints a JSON report and exits 0 when training is possible, 1 otherwise.  Training is never started by this
script; train.py calls it and refuses to run when the requirements are not met.
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import platform
import shutil
import sys

from training.scripts.common import ROOT, load_config

PACKAGES = ["torch", "transformers", "peft", "datasets", "accelerate", "pyarrow"]
REQUIRED = ("torch", "transformers", "peft", "accelerate", "pyarrow")


def total_ram_gb() -> float | None:
    try:
        import psutil  # type: ignore

        return round(psutil.virtual_memory().total / 1024**3, 1)
    except ImportError:
        pass
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return round(stat.ullTotalPhys / 1024**3, 1)
        return None
    try:
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3, 1)
    except (ValueError, OSError, AttributeError):
        return None


def gpu_info() -> dict:
    info = {"cuda_available": False, "devices": [], "torch_cuda_build": None}
    if importlib.util.find_spec("torch") is None:
        info["note"] = "PyTorch is not installed."
        return info
    import torch

    info["torch_version"] = torch.__version__
    info["torch_cuda_build"] = torch.version.cuda
    if torch.cuda.is_available():
        info["cuda_available"] = True
        for i in range(torch.cuda.device_count()):
            p = torch.cuda.get_device_properties(i)
            info["devices"].append({"index": i, "name": p.name, "vram_gb": round(p.total_memory / 1024**3, 1),
                                    "compute_capability": f"{p.major}.{p.minor}"})
    elif torch.version.cuda is None:
        info["note"] = "This PyTorch build is CPU-only (no CUDA)."
    return info


def check(config: dict | None = None) -> dict:
    """CPU training is allowed (small subsets); a CUDA GPU is used automatically when present."""
    cfg = config or load_config()
    req = cfg.get("requirements", {})
    gpu = gpu_info()
    ram = total_ram_gb()
    disk = round(shutil.disk_usage(ROOT).free / 1024**3, 1)
    packages = {p: importlib.util.find_spec(p) is not None for p in PACKAGES}
    blockers, warnings = [], []
    missing = [p for p in REQUIRED if not packages[p]]
    if missing:
        blockers.append("Missing Python packages: " + ", ".join(missing) + " (pip install -r training/requirements-training.txt).")
    if ram is not None and ram < req.get("min_ram_gb", 8):
        blockers.append(f"{ram} GB RAM, {req.get('min_ram_gb')} GB required.")
    if disk < req.get("min_disk_gb", 5):
        blockers.append(f"{disk} GB free disk space, {req.get('min_disk_gb')} GB required.")
    processed = ROOT / cfg["dataset"]["processed_dir"] / "train.parquet"
    if not processed.exists():
        blockers.append("Processed dataset not found: run download_dataset then preprocess first.")
    elif packages.get("pyarrow"):
        try:
            from training.scripts.diagnose_dataset import verify_training_dataset

            verify_training_dataset(cfg)
        except Exception as exc:
            blockers.append(str(exc))
    device = "cuda" if gpu["cuda_available"] and cfg.get("training", {}).get("device", "auto") in ("auto", "cuda") else "cpu"
    if device == "cpu":
        warnings.append("No CUDA GPU: training runs on CPU (float32). Keep max_train_samples small "
                        "(a few hundred examples, about 1 hour on a laptop CPU); use a GPU for full training.")
    return {"platform": platform.platform(), "python": sys.version.split()[0], "cpu_count": os.cpu_count(),
            "ram_gb": ram, "disk_free_gb": disk, "gpu": gpu, "device": device, "packages": packages, "requirements": req,
            "base_model": cfg["model"]["base"], "can_train": not blockers, "blockers": blockers, "warnings": warnings,
            "alternatives": [] if not blockers else [
                "Install the missing packages / free disk space, then retry.",
                "Run the same scripts on a machine or notebook with an NVIDIA GPU for full training.",
                "Use 'python -m training.scripts.train --dry-run' to validate data and configuration.",
            ]}


def main() -> None:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args()
    report = check()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["can_train"] else 1)


if __name__ == "__main__":
    main()
