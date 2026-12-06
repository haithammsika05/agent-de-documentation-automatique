"""Run the whole DocuAgent-CodeDoc pipeline: generate → clean → deduplicate → validate → split → export → statistics.

Usage:  python -m dataset.scripts.run_pipeline [--skip-generate] [--seed 42]
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from dataset.scripts import (clean_dataset, deduplicate_dataset, export_alpaca, export_sharegpt, generate_dataset,
                             split_dataset, statistics, validate_dataset)
from dataset.scripts.common import REPORTS


def run(skip_generate: bool = False, seed: int = 42) -> dict:
    steps = []
    if not skip_generate:
        steps.append(("generate", lambda: generate_dataset.main_with(seed)))
    steps += [("clean", clean_dataset.main), ("deduplicate", deduplicate_dataset.main), ("validate", validate_dataset.main),
              ("split", split_dataset.main), ("export_alpaca", export_alpaca.main), ("export_sharegpt", export_sharegpt.main),
              ("statistics", statistics.main)]
    timings = {}
    argv = sys.argv
    try:
        for name, fn in steps:
            sys.argv = [name]
            t = time.perf_counter()
            print(f"== {name}", flush=True)
            fn()
            timings[name] = round(time.perf_counter() - t, 2)
    finally:
        sys.argv = argv
    stats = json.loads((REPORTS / "statistics.json").read_text(encoding="utf-8"))
    return {"timings_sec": timings, "final_verified": stats["final_verified"], "target_reached": stats["target_reached"]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--skip-generate", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    print(json.dumps(run(args.skip_generate, args.seed), indent=2))


if __name__ == "__main__":
    main()
