"""Evaluate static analysis vs Ollama base model vs fine-tuned model on the held-out test split.

    python -m training.scripts.evaluate --modes static ollama_base finetuned --limit 70

Results: dataset/evaluation/results_<timestamp>.json, latest.json, predictions_<timestamp>.jsonl,
final_report.md and human_evaluation.csv.  Modes whose model is not available are reported as ``not_run``.
"""

from __future__ import annotations

import argparse
import json
import sys

from training.scripts.common import ROOT

sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.services.evaluation_service import MODES, run_evaluation  # noqa: E402


def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    ap.add_argument("--limit", type=int, default=None, help="stratified sample size (LLM modes are slow on CPU)")
    ap.add_argument("--ollama-url", default=s.ollama_base_url)
    ap.add_argument("--base-model", default=s.ollama_model)
    ap.add_argument("--finetuned-model", default=s.ollama_finetuned_model)
    args = ap.parse_args()
    rep = run_evaluation(args.modes, args.limit, args.ollama_url, args.base_model, args.finetuned_model,
                         progress=lambda d, t, c: print(f"\r{d}/{t} {c}    ", end="", file=sys.stderr, flush=True))
    print(file=sys.stderr)
    print(json.dumps({m: ({"status": v["status"], "all": v["metrics"]["_all"]} if v["status"] == "completed" else v)
                      for m, v in rep["modes"].items()}, indent=2))


if __name__ == "__main__":
    main()
