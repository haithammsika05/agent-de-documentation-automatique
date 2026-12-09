"""Validate a trained LoRA adapter and promote it to models/finetuned only when it is better than the base model.

    python -m training.scripts.validate                      # latest run, recompute validation loss, promote if better
    python -m training.scripts.validate --run run_2026... --no-promote

Checks
------
1. The adapter files exist and load on top of the base model.
2. Validation loss (same validation subset) of the adapter is lower than the base model's.
3. The adapter generates non-empty descriptions on validation samples.

Promotion copies the adapter to models/finetuned and writes model_card.json; a previous fine-tuned adapter is
moved to models/finetuned_previous/<timestamp> first, so nothing is destroyed.  models/base is never touched.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from training.scripts.common import load_config, log, now, read_json, resolve, stamp, write_json
from training.scripts.preprocess import load_split


def latest_run(cfg: dict) -> Path | None:
    root = resolve(cfg["training"]["checkpoints_dir"])
    runs = sorted((p for p in root.glob("*/run_summary.json")), key=lambda p: p.stat().st_mtime) if root.exists() else []
    return runs[-1].parent if runs else None


def promote_adapter(cfg: dict, run_dir: Path, card: dict) -> Path:
    target = resolve(cfg["model"]["finetuned_dir"])
    if target.exists() and any(target.iterdir()):
        backup = target.parent / "finetuned_previous" / stamp()
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(target), str(backup))
        card["previous_adapter_backup"] = str(backup)
    shutil.copytree(run_dir / "adapter", target)
    write_json(target / "model_card.json", card)
    return target


def validate_run(cfg: dict, run_dir: Path, promote: bool = True, recompute_loss: bool = False,
                 model=None, tokenizer=None, n_generate: int = 5) -> dict:
    from training.scripts.summarizer import Summarizer

    summary = read_json(run_dir / "run_summary.json") or {}
    adapter = run_dir / "adapter"
    checks: dict[str, dict] = {}
    if not (adapter / "adapter_config.json").exists():
        verdict = {"run_id": run_dir.name, "valid": False, "promoted": False, "checks": {"adapter_files": {"ok": False}},
                   "reason": "adapter files missing"}
        write_json(run_dir / "validation.json", verdict)
        return verdict
    checks["adapter_files"] = {"ok": True}
    s = Summarizer.from_loaded(cfg, model, tokenizer, adapter) if model is not None else Summarizer(cfg, adapter_dir=adapter)
    val_rows = load_split(cfg, "validation", cfg["training"]["max_eval_samples"], cfg["training"]["seed"])
    base_loss, ft_loss = summary.get("base_eval_loss"), summary.get("finetuned_eval_loss")
    if recompute_loss or base_loss is None or ft_loss is None:
        base_loss, ft_loss = s.loss(val_rows, use_adapter=False), s.loss(val_rows, use_adapter=True)
    checks["validation_loss"] = {"ok": ft_loss < base_loss, "base": base_loss, "finetuned": ft_loss,
                                 "validation_examples": len(val_rows)}
    samples = []
    for r in val_rows[:n_generate]:
        text, sec = s.generate(r["code"], use_adapter=True)
        samples.append({"func_name": r["func_name"], "reference": r["target"], "generated": text, "seconds": sec})
    checks["generation"] = {"ok": all(x["generated"] for x in samples), "samples": samples}
    valid = all(c["ok"] for c in checks.values())
    verdict = {"run_id": run_dir.name, "validated_at": now(), "valid": valid, "checks": checks, "promoted": False}
    if valid and promote:
        card = {"name": "documind-qwen2.5-coder-0.5b-csn-lora", "base_model": cfg["model"]["base"],
                "dataset": cfg["dataset"]["hf_id"], "task": "Python code -> one-sentence description",
                "run_id": run_dir.name, "promoted_at": now(), "train_examples": summary.get("train_examples"),
                "full_training": summary.get("full_training"), "epochs": summary.get("epochs"),
                "train_loss": summary.get("train_loss"), "base_eval_loss": base_loss, "finetuned_eval_loss": ft_loss,
                "device": summary.get("device"), "lora": summary.get("lora"), "prompt": cfg["prompt"],
                "max_source_tokens": cfg["training"]["max_source_tokens"]}
        verdict["promoted_to"] = str(promote_adapter(cfg, run_dir, card))
        verdict["promoted"] = True
    elif not valid:
        verdict["reason"] = "; ".join(k for k, c in checks.items() if not c["ok"]) + " check failed - adapter NOT promoted"
    write_json(run_dir / "validation.json", verdict)
    log("validation", run_id=run_dir.name, valid=valid, promoted=verdict["promoted"], base_loss=base_loss, ft_loss=ft_loss)
    return verdict


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", help="run id in training/checkpoints (default: latest)")
    ap.add_argument("--no-promote", action="store_true")
    ap.add_argument("--keep-loss", action="store_true", help="reuse the losses stored in run_summary.json")
    args = ap.parse_args()
    cfg = load_config()
    run_dir = resolve(cfg["training"]["checkpoints_dir"]) / args.run if args.run else latest_run(cfg)
    if run_dir is None or not run_dir.exists():
        raise SystemExit("No training run found. Run: python -m training.scripts.train")
    print(json.dumps(validate_run(cfg, run_dir, promote=not args.no_promote, recompute_loss=not args.keep_loss), indent=2))


if __name__ == "__main__":
    main()
