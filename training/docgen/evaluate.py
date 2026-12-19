"""Evaluate the trained DocGen model on the held-out test split (repositories never seen in training).

    python -m training.docgen.evaluate                    # models/docgen, limits from evaluation.max_test_per_source
    python -m training.docgen.evaluate --model-dir training/docgen_runs/<run>/ --beam 4

Writes reports/docgen_evaluation.json (overall + per-source metrics) and reports/docgen_test_samples.jsonl.
Reference baseline computed on the same rows: the "signature template" (summary = function name split into words,
Args listing the signature parameters), so the learned model can be compared with a non-learned heuristic.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

from training.docgen import metrics as M
from training.docgen.data import load_split, write_jsonl
from training.docgen.inference import DocGenerator
from training.docgen.prepare import load_config
from training.docgen.train import evaluate_loss, Encoded, generate
from training.scripts.common import REPORTS, now, resolve, write_json


def template_baseline(row: dict) -> str:
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", row["name"].strip("_")).replace("_", " ").lower().split()
    lines = [(" ".join(words).capitalize() or "Function") + "."]
    if row["params"]:
        lines.append("Args:")
        lines.extend(f"    {p}: The {p.replace('_', ' ')}." for p in row["params"])
    return "\n".join(lines)


def evaluate(cfg: dict, model_dir: str | Path, beam: int = 1) -> dict[str, Any]:
    gen = DocGenerator.load(model_dir)
    rows = load_split(cfg, "test", cfg["evaluation"]["max_test_per_source"], cfg["training"]["seed"])
    train_groups = set()
    with (resolve(cfg["output"]["dir"]) / "train.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            train_groups.add(json.loads(line)["repo_group"])
    leak = {r["repo_group"] for r in rows} & train_groups
    if leak:
        raise ValueError(f"test repositories also present in train: {sorted(leak)[:10]}")
    trained = (gen.use_ast, gen.max_ast_words)
    if trained != (cfg["training"].get("use_ast", True), cfg["training"].get("max_ast_words")):
        cfg["training"]["use_ast"], cfg["training"]["max_ast_words"] = trained  # rebuild inputs as at training
        rows = load_split(cfg, "test", cfg["evaluation"]["max_test_per_source"], cfg["training"]["seed"])
    started = time.perf_counter()
    loss = evaluate_loss(gen.model, Encoded(rows, gen.codec), gen.codec.pad, gen.device, 64)
    hyps = generate(gen.model, gen.codec, [r["input"] for r in rows], gen.device, gen.max_new_tokens, beam_size=beam)
    runtime = time.perf_counter() - started
    refs = [r["target"] for r in rows]
    sigs = [r["params"] for r in rows]
    base = [template_baseline(r) for r in rows]
    report: dict[str, Any] = {
        "created_at": now(), "model_dir": str(resolve(model_dir)), "decoding": f"beam{beam}" if beam > 1 else "greedy",
        "test_examples": len(rows), "test_repositories": len({r["repo_group"] for r in rows}),
        "train_test_repository_overlap": 0, "runtime_sec": round(runtime, 1),
        "overall": {**loss, **M.all_metrics(refs, hyps, sigs)},
        "baseline_signature_template": M.all_metrics(refs, base, sigs),
        "per_source": {}, "per_kind": {},
    }
    for key, field in (("per_source", "source"), ("per_kind", "kind")):
        for val in sorted({r[field] for r in rows}):
            idx = [i for i, r in enumerate(rows) if r[field] == val]
            report[key][val] = M.all_metrics([refs[i] for i in idx], [hyps[i] for i in idx], [sigs[i] for i in idx])
    REPORTS.mkdir(parents=True, exist_ok=True)
    write_json(REPORTS / "docgen_evaluation.json", report)
    write_jsonl(REPORTS / "docgen_test_samples.jsonl",
                [{"id": r["id"], "source": r["source"], "signature": r["signature"], "reference": ref, "generated": h}
                 for r, ref, h in list(zip(rows, refs, hyps))[:200]])
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate DocGen on the test split")
    ap.add_argument("--model-dir", default=None)
    ap.add_argument("--beam", type=int, default=None)
    args = ap.parse_args()
    cfg = load_config()
    model_dir = args.model_dir or cfg["training"]["best_dir"]
    if not DocGenerator.available(model_dir):
        print(f"No trained model in {model_dir}: run `python -m training.docgen.train` first.", file=sys.stderr)
        raise SystemExit(1)
    rep = evaluate(cfg, model_dir, args.beam or cfg["evaluation"]["beam_size"])
    print(json.dumps({k: rep[k] for k in ("test_examples", "overall", "baseline_signature_template", "per_source")}, indent=2))


if __name__ == "__main__":
    main()
