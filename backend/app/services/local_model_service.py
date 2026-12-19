"""Local Hugging Face models used by DocuMind: the original Qwen2.5-Coder-0.5B-Instruct (models/base) and the
same model + the fine-tuned LoRA adapter (models/finetuned).  Loaded lazily, once, and shared by requests."""

from __future__ import annotations

import sys
import threading
from typing import Any

from app.core.config import ROOT_DIR, get_settings

if str(ROOT_DIR) not in sys.path:  # training/ is a sibling package of backend/
    sys.path.insert(0, str(ROOT_DIR))

_lock = threading.Lock()
_cache: dict[str, Any] = {}


class LocalModelUnavailable(RuntimeError):
    pass


def _cfg() -> dict:
    from training.scripts.common import load_config

    return load_config(get_settings().training_config)


def _docgen_dir() -> str:
    from training.docgen.prepare import load_config as load_docgen_config

    return load_docgen_config()["training"]["best_dir"]


def docgen_available() -> bool:
    from training.docgen.inference import DocGenerator

    return DocGenerator.available(_docgen_dir())


def get_docgen():
    """The DocGen Transformer trained from scratch (models/docgen), loaded once."""
    from training.docgen.inference import DocGenerator

    with _lock:
        if "docgen" not in _cache:
            if not DocGenerator.available(_docgen_dir()):
                raise LocalModelUnavailable("No DocGen model in models/docgen: run python -m training.docgen.train.")
            _cache["docgen"] = DocGenerator.load(_docgen_dir())
        return _cache["docgen"]


def availability() -> dict[str, Any]:
    from training.scripts.summarizer import base_available, finetuned_available

    cfg = _cfg()
    return {"base": base_available(cfg), "finetuned": finetuned_available(cfg), "base_model": cfg["model"]["base"],
            "docgen": docgen_available(), "loaded": sorted(_cache)}


def get_summarizer(finetuned: bool):
    """Return (summarizer, use_adapter). One model instance with the adapter serves both modes when possible."""
    from training.scripts.summarizer import Summarizer, base_available, finetuned_available, finetuned_dir

    cfg = _cfg()
    if not base_available(cfg):
        raise LocalModelUnavailable("The base model is not downloaded (models/base). Run a training or "
                                    "python -m training.scripts.train --dry-run after downloading it.")
    has_ft = finetuned_available(cfg)
    if finetuned and not has_ft:
        raise LocalModelUnavailable("No validated fine-tuned adapter in models/finetuned. Train a model first.")
    key = "with_adapter" if has_ft else "base_only"
    with _lock:
        if key not in _cache:
            for k in [k for k in _cache if k != "docgen"]:  # the adapter changed (promotion): drop the old instance
                del _cache[k]
            _cache[key] = Summarizer(cfg, adapter_dir=finetuned_dir(cfg) if has_ft else None)
        return _cache[key], finetuned


def reset() -> None:
    with _lock:
        _cache.clear()
