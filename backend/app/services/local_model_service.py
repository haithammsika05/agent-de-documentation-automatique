"""DocGen, the documentation model trained from scratch in this project (models/docgen).
Loaded lazily, once, and shared by requests."""

from __future__ import annotations

import sys
import threading
from typing import Any

from app.core.config import ROOT_DIR

if str(ROOT_DIR) not in sys.path:  # training/ is a sibling package of backend/
    sys.path.insert(0, str(ROOT_DIR))

_lock = threading.Lock()
_cache: dict[str, Any] = {}


class LocalModelUnavailable(RuntimeError):
    pass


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
    return {"docgen": docgen_available(), "loaded": sorted(_cache)}


def reset() -> None:
    with _lock:
        _cache.clear()
