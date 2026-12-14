"""LoRA fine-tuning of Qwen2.5-Coder on CodeSearchNet-Python (input: Python code -> output: description).

    python -m training.scripts.train --dry-run                    # check config, data and resources; no model loaded
    python -m training.scripts.train                              # experimental run (training.max_train_samples)
    python -m training.scripts.train --max-samples 2000 --epochs 2
    python -m training.scripts.train --full                       # the whole training split (GPU recommended)

Each run lives in training/checkpoints/<run_id>/ (Trainer checkpoints, best adapter, loss_history.csv,
run_summary.json).  The validation loss of the *original* model is measured first (a fresh LoRA adapter is an
exact no-op), then after training.  The adapter is promoted to models/finetuned only when validate.py confirms
it beats the base model; the base model in models/base is never modified.
Progress is written to training/logs/status.json (read by the "Dataset & Entrainement" page).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import traceback
from pathlib import Path

from training.scripts.check_resources import check
from training.scripts.common import REPORTS, load_config, log, now, resolve, stamp, write_json, write_status
from training.scripts.preprocess import load_split


def plan(cfg: dict, n_train: int) -> dict:
    t = cfg["training"]
    eff = t["per_device_batch_size"] * t["gradient_accumulation_steps"]
    steps_per_epoch = max(1, -(-n_train // eff))
    return {"train_examples": n_train, "effective_batch": eff, "steps_per_epoch": steps_per_epoch,
            "optimizer_steps": steps_per_epoch * t["epochs"], "epochs": t["epochs"], "base_model": cfg["model"]["base"],
            "lora_r": cfg["lora"]["r"], "full_training": t["max_train_samples"] is None}


def dry_run(cfg: dict) -> dict:
    from training.scripts.diagnose_dataset import verify_training_dataset

    res = check(cfg)
    problems = []
    train: list[dict] = []
    val: list[dict] = []
    try:
        verify_training_dataset(cfg)
        train = load_split(cfg, "train", cfg["training"]["max_train_samples"], cfg["training"]["seed"],
                           columns=["id", "func_name", "code", "summary", "target"])
        val = load_split(cfg, "validation", cfg["training"]["max_eval_samples"], cfg["training"]["seed"],
                         columns=["id", "func_name", "code", "summary", "target"])
    except (SystemExit, ValueError) as exc:
        problems.append(str(exc))
    for name, rows in (("train", train), ("validation", val)):
        if not rows and not problems:
            problems.append(f"{name} split is empty")
        bad = [r["id"] for r in rows if not r["code"].strip() or not (r.get("summary") or r.get("target") or "").strip()]
        if bad:
            problems.append(f"{name}: {len(bad)} rows with empty code/summary")
    result = {"mode": "dry_run", "resources": res, "problems": problems, "planned": plan(cfg, len(train)),
              "validation_examples": len(val), "would_train": res["can_train"] and not problems}
    write_status(reset=True, state="dry_run_ok" if result["would_train"] else "dry_run_failed", mode="dry_run",
                 finished_at=now(), planned=result["planned"], blockers=res["blockers"], problems=problems, trained=False)
    log("dry_run", **{k: v for k, v in result["planned"].items()}, can_train=res["can_train"])
    return result


def train(cfg: dict, run_name: str | None = None, promote: bool = True) -> dict:
    import torch
    from peft import LoraConfig, get_peft_model
    from torch.utils.data import DataLoader
    from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainerCallback, TrainingArguments

    from training.scripts.diagnose_dataset import verify_training_dataset
    from training.scripts.summarizer import LazyEncodedDataset, collate, ensure_base_model, pick_device, set_threads

    t, lcfg = cfg["training"], cfg["lora"]
    run_id = run_name or f"run_{stamp()}"
    run_dir = resolve(t["checkpoints_dir"]) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    device = pick_device(cfg)
    set_threads(cfg)
    torch.manual_seed(t["seed"])
    write_status(reset=True, state="loading", mode="train", run_id=run_id, run_dir=str(run_dir), device=device,
                 started_at=now(), trained=False, base_model=cfg["model"]["base"], pid=os.getpid(),
                 max_train_samples=t["max_train_samples"], epochs=t["epochs"])

    verify_training_dataset(cfg)
    train_rows = load_split(cfg, "train", t["max_train_samples"], t["seed"],
                            columns=["id", "func_name", "code", "summary", "target"])
    val_rows = load_split(cfg, "validation", t["max_eval_samples"], t["seed"],
                          columns=["id", "func_name", "code", "summary", "target"])
    for name, rows in (("train", train_rows), ("validation", val_rows)):
        if not rows:
            raise ValueError(f"{name} split is empty; aborting training.")
        bad = sum(1 for r in rows if not r["code"].strip() or not (r.get("summary") or r.get("target") or "").strip())
        if bad:
            raise ValueError(f"{name} split contains {bad} row(s) with empty code or summary; run preprocess --force.")
    p = plan(cfg, len(train_rows))
    log("plan", run_id=run_id, device=device, **p)

    base_dir = ensure_base_model(cfg)
    tokenizer = AutoTokenizer.from_pretrained(str(base_dir))
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float32
    model = AutoModelForCausalLM.from_pretrained(str(base_dir), dtype=dtype)
    model = get_peft_model(model, LoraConfig(r=lcfg["r"], lora_alpha=lcfg["alpha"], lora_dropout=lcfg["dropout"],
                                             target_modules=lcfg["target_modules"], task_type="CAUSAL_LM"))
    trainable = sum(p_.numel() for p_ in model.parameters() if p_.requires_grad)
    total = sum(p_.numel() for p_ in model.parameters())

    train_ds = LazyEncodedDataset(train_rows, tokenizer, cfg)
    val_ds = LazyEncodedDataset(val_rows, tokenizer, cfg)
    collator = collate(tokenizer)
    probe_loader = DataLoader(train_ds, batch_size=min(t["per_device_batch_size"], len(train_ds)), collate_fn=collator)
    probe_batch = next(iter(probe_loader))
    masked_tokens = int((probe_batch["labels"] == -100).sum())
    target_tokens = int((probe_batch["labels"] != -100).sum())
    if masked_tokens <= 0 or target_tokens <= 0:
        raise ValueError(f"Invalid label masking in DataLoader batch: masked={masked_tokens}, target={target_tokens}")
    log("dataloader_check", batch_shape=list(probe_batch["input_ids"].shape),
        masked_tokens=masked_tokens, target_tokens=target_tokens)
    history_file = run_dir / "loss_history.csv"
    with history_file.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(["step", "epoch", "train_loss", "eval_loss", "learning_rate", "time"])

    class StatusCallback(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kw):
            logs = logs or {}
            row = [state.global_step, round(state.epoch or 0, 4), logs.get("loss"), logs.get("eval_loss"),
                   logs.get("learning_rate"), now()]
            if row[2] is not None or row[3] is not None:
                with history_file.open("a", newline="", encoding="utf-8") as fh:
                    csv.writer(fh).writerow(row)
            fields = {"state": "training", "step": state.global_step, "max_steps": state.max_steps,
                      "epoch": round(state.epoch or 0, 3), "progress": round(state.global_step / max(state.max_steps, 1), 4)}
            if "loss" in logs:
                fields["train_loss"] = round(logs["loss"], 5)
            if "eval_loss" in logs:
                fields["eval_loss"] = round(logs["eval_loss"], 5)
            write_status(**fields)
            log("train_log", step=state.global_step, epoch=fields["epoch"],
                **{k: round(v, 5) if isinstance(v, float) else v for k, v in logs.items() if k not in ("epoch", "step")})

    args = TrainingArguments(
        output_dir=str(run_dir / "checkpoints"), num_train_epochs=t["epochs"], learning_rate=t["learning_rate"],
        per_device_train_batch_size=t["per_device_batch_size"], per_device_eval_batch_size=t["per_device_batch_size"],
        gradient_accumulation_steps=t["gradient_accumulation_steps"],
        warmup_steps=int(round(t["warmup_ratio"] * p["optimizer_steps"])),
        weight_decay=t["weight_decay"], lr_scheduler_type=t["lr_scheduler"], logging_steps=t["logging_steps"],
        eval_strategy="steps", eval_steps=t["eval_steps"], save_strategy="steps", save_steps=t["save_steps"],
        save_total_limit=t["save_total_limit"], load_best_model_at_end=True, metric_for_best_model="eval_loss",
        greater_is_better=False, seed=t["seed"], report_to=[], use_cpu=device == "cpu",
        bf16=dtype == torch.bfloat16, dataloader_num_workers=0, remove_unused_columns=False, disable_tqdm=False)
    trainer = Trainer(model=model, args=args, train_dataset=train_ds, eval_dataset=val_ds,
                      data_collator=collator, callbacks=[StatusCallback()])

    write_status(state="evaluating_base", trainable_params=trainable, total_params=total, planned=p)
    base_eval = trainer.evaluate()["eval_loss"]  # LoRA B matrices start at zero: this is the original model
    log("base_eval", eval_loss=round(base_eval, 5))
    write_status(state="training", base_eval_loss=round(base_eval, 5), step=0, max_steps=p["optimizer_steps"], progress=0.0)
    started = time.perf_counter()
    result = trainer.train()
    runtime = round(time.perf_counter() - started, 1)
    final_eval = trainer.evaluate()["eval_loss"]  # best checkpoint (load_best_model_at_end)

    adapter_dir = run_dir / "adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    summary = {
        "run_id": run_id, "created_at": now(), "device": device, "base_model": cfg["model"]["base"],
        "dataset": cfg["dataset"]["hf_id"], "train_examples": len(train_rows), "validation_examples": len(val_rows),
        "full_training": t["max_train_samples"] is None, "epochs": t["epochs"], "optimizer_steps": trainer.state.global_step,
        "trainable_params": trainable, "total_params": total, "lora": lcfg,
        "hyperparameters": {k: t[k] for k in ("learning_rate", "per_device_batch_size", "gradient_accumulation_steps",
                                              "warmup_ratio", "lr_scheduler", "max_source_tokens", "max_target_tokens", "seed")},
        "train_loss": round(result.metrics.get("train_loss", float("nan")), 5), "train_runtime_sec": runtime,
        "base_eval_loss": round(base_eval, 5), "finetuned_eval_loss": round(final_eval, 5),
        "best_checkpoint": trainer.state.best_model_checkpoint, "adapter_dir": str(adapter_dir),
    }
    write_json(run_dir / "run_summary.json", summary)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "training_loss.csv").write_text(history_file.read_text(encoding="utf-8"), encoding="utf-8")
    write_json(REPORTS / "training_summary.json", summary)
    write_status(state="validating", trained=True, train_loss=summary["train_loss"], eval_loss=summary["finetuned_eval_loss"],
                 base_eval_loss=summary["base_eval_loss"], train_runtime_sec=runtime, adapter_dir=str(adapter_dir))
    log("trained", **{k: summary[k] for k in ("run_id", "train_loss", "base_eval_loss", "finetuned_eval_loss", "train_runtime_sec")})

    from training.scripts.validate import validate_run

    del trainer
    verdict = validate_run(cfg, run_dir, promote=promote and cfg["training"].get("promote_if_better", True),
                           model=model, tokenizer=tokenizer)
    write_status(state="completed", finished_at=now(), validation=verdict, promoted=verdict["promoted"])
    return {**summary, "validation": verdict}


def main() -> None:
    ap = argparse.ArgumentParser(description="Fine-tune Qwen2.5-Coder (LoRA) on CodeSearchNet-Python")
    ap.add_argument("--dry-run", action="store_true", help="validate config, data and resources without loading the model")
    ap.add_argument("--max-samples", type=int, help="override training.max_train_samples")
    ap.add_argument("--full", action="store_true", help="use the whole training split")
    ap.add_argument("--epochs", type=int, help="override training.epochs")
    ap.add_argument("--run-name")
    ap.add_argument("--no-promote", action="store_true", help="never copy the adapter to models/finetuned")
    args = ap.parse_args()
    cfg = load_config()
    if args.full:
        cfg["training"]["max_train_samples"] = None
    elif args.max_samples:
        cfg["training"]["max_train_samples"] = args.max_samples
    if args.epochs:
        cfg["training"]["epochs"] = args.epochs
    if args.dry_run:
        print(json.dumps(dry_run(cfg), indent=2, default=str))
        return
    res = check(cfg)
    if not res["can_train"]:
        write_status(reset=True, state="refused", mode="train", trained=False, finished_at=now(), blockers=res["blockers"])
        log("refused", blockers=" | ".join(res["blockers"]))
        print(json.dumps({"refused": True, "blockers": res["blockers"], "alternatives": res["alternatives"]}, indent=2))
        sys.exit(2)
    try:
        out = train(cfg, args.run_name, promote=not args.no_promote)
    except Exception as exc:
        write_status(state="failed", trained=False, finished_at=now(), error=f"{type(exc).__name__}: {exc}")
        log("failed", error=str(exc), trace=traceback.format_exc()[-2000:])
        raise
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
