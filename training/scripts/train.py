"""LoRA / QLoRA fine-tuning of Qwen2.5-Coder on the DocuAgent-CodeDoc dataset.

    python -m training.scripts.train --dry-run     # validate config + data + resources, no model loaded
    python -m training.scripts.train               # real training (refused when check_resources fails)

Backends: Unsloth (fast, when installed) or Hugging Face transformers + PEFT + TRL.
Progress is written to training/logs/status.json and training/logs/train_log.jsonl, which the Fine-Tuning page reads.
The status is only set to ``completed`` after the trainer actually finished and the adapter was saved.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback

from training.scripts.check_resources import check
from training.scripts.common import load_config, log, now, resolve, write_status
from training.scripts.prepare_training import prepare


def load_rows(path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def dry_run(cfg: dict) -> dict:
    report = prepare(use_tokenizer=False)
    resources = check(cfg)
    train = load_rows(resolve(cfg["data"]["train_file"]))
    val = load_rows(resolve(cfg["data"]["validation_file"]))
    problems = []
    for name, rows in (("train", train), ("validation", val)):
        if not rows:
            problems.append(f"{name} split is empty")
        for r in rows[:50]:
            roles = [m["role"] for m in r["messages"]]
            if roles != ["system", "user", "assistant"]:
                problems.append(f"{r['id']}: unexpected roles {roles}")
    hp = cfg["hyperparameters"]
    eff_batch = hp["per_device_batch_size"] * hp["gradient_accumulation_steps"]
    steps = (len(train) // max(eff_batch, 1) + 1) * hp["epochs"]
    result = {"mode": "dry_run", "data": report, "resources": resources, "problems": problems,
              "planned": {"examples": len(train), "effective_batch": eff_batch, "optimizer_steps": steps,
                          "base_model": cfg["base_model"], "method": cfg["method"], "lora_r": cfg["lora"]["r"]},
              "would_train": resources["can_train"] and not problems}
    write_status(reset=True, state="dry_run_ok" if not problems else "dry_run_failed", mode="dry_run", finished_at=now(),
                 planned=result["planned"], blockers=resources["blockers"], problems=problems, trained=False)
    log("dry_run", examples=len(train), steps=steps, can_train=resources["can_train"])
    return result


def train(cfg: dict) -> None:
    hp, lcfg = cfg["hyperparameters"], cfg["lora"]
    out_dir = resolve(cfg["output"]["checkpoints_dir"])
    adapter_dir = resolve(cfg["output"]["adapter_dir"])
    use_unsloth = cfg.get("backend") == "unsloth" or (cfg.get("backend") == "auto" and _has("unsloth"))
    write_status(reset=True, state="loading_model", mode="train", backend="unsloth" if use_unsloth else "peft", started_at=now(), trained=False,
                 base_model=cfg["base_model"], pid=os.getpid())
    from datasets import load_dataset
    from transformers import TrainerCallback

    data = load_dataset("json", data_files={"train": str(resolve(cfg["data"]["train_file"])),
                                            "validation": str(resolve(cfg["data"]["validation_file"]))})
    if use_unsloth:
        from unsloth import FastLanguageModel

        model, tokenizer = FastLanguageModel.from_pretrained(cfg["base_model"], max_seq_length=cfg["data"]["max_seq_length"],
                                                             load_in_4bit=cfg["method"] == "qlora")
        model = FastLanguageModel.get_peft_model(model, r=lcfg["r"], lora_alpha=lcfg["alpha"], lora_dropout=lcfg["dropout"],
                                                 target_modules=lcfg["target_modules"], random_state=hp["seed"])
    else:
        import torch
        from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"])
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                   bnb_4bit_compute_dtype=torch.bfloat16) if cfg["method"] == "qlora" else None
        model = AutoModelForCausalLM.from_pretrained(cfg["base_model"], quantization_config=quant, device_map="auto",
                                                     torch_dtype=torch.bfloat16)
        if quant is not None:
            model = prepare_model_for_kbit_training(model)
        model = get_peft_model(model, LoraConfig(r=lcfg["r"], lora_alpha=lcfg["alpha"], lora_dropout=lcfg["dropout"],
                                                 target_modules=lcfg["target_modules"], task_type="CAUSAL_LM"))

    def fmt(batch):
        return {"text": [tokenizer.apply_chat_template(m, tokenize=False) for m in batch["messages"]]}

    data = data.map(fmt, batched=True, remove_columns=data["train"].column_names)

    class StatusCallback(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kw):
            logs = logs or {}
            log("train_step", step=state.global_step, max_steps=state.max_steps, epoch=round(state.epoch or 0, 3),
                **{k: round(v, 5) if isinstance(v, float) else v for k, v in logs.items()})
            write_status(state="training", step=state.global_step, max_steps=state.max_steps, epoch=state.epoch,
                         last_logs=logs)

    from trl import SFTConfig, SFTTrainer

    args = SFTConfig(output_dir=str(out_dir), num_train_epochs=hp["epochs"], learning_rate=hp["learning_rate"],
                     per_device_train_batch_size=hp["per_device_batch_size"], gradient_accumulation_steps=hp["gradient_accumulation_steps"],
                     warmup_ratio=hp["warmup_ratio"], weight_decay=hp["weight_decay"], lr_scheduler_type=hp["lr_scheduler"],
                     logging_steps=hp["logging_steps"], eval_strategy="steps", eval_steps=hp["eval_steps"],
                     save_steps=hp["save_steps"], seed=hp["seed"], bf16=True, report_to=[],
                     max_seq_length=cfg["data"]["max_seq_length"], dataset_text_field="text")
    trainer = SFTTrainer(model=model, tokenizer=tokenizer, train_dataset=data["train"], eval_dataset=data["validation"],
                         args=args, callbacks=[StatusCallback()])
    write_status(state="training", step=0)
    result = trainer.train()
    metrics = trainer.evaluate()
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))
    write_status(state="completed", trained=True, finished_at=now(), adapter_dir=str(adapter_dir),
                 train_metrics=result.metrics, eval_metrics=metrics)
    log("completed", adapter_dir=str(adapter_dir), **{k: v for k, v in metrics.items() if isinstance(v, (int, float))})


def _has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


def main() -> None:
    ap = argparse.ArgumentParser(description="Fine-tune Qwen2.5-Coder with LoRA/QLoRA")
    ap.add_argument("--dry-run", action="store_true", help="validate everything without loading the model")
    args = ap.parse_args()
    cfg = load_config()
    if args.dry_run:
        print(json.dumps(dry_run(cfg), indent=2, default=str))
        return
    resources = check(cfg)
    if not resources["can_train"]:
        write_status(reset=True, state="refused", mode="train", trained=False, finished_at=now(), blockers=resources["blockers"])
        log("refused", blockers=" | ".join(resources["blockers"]))
        print(json.dumps({"refused": True, "blockers": resources["blockers"], "alternatives": resources["alternatives"]}, indent=2))
        sys.exit(2)
    prepare(use_tokenizer=True)
    try:
        train(cfg)
    except Exception as exc:
        write_status(state="failed", trained=False, finished_at=now(), error=f"{type(exc).__name__}: {exc}")
        log("failed", error=str(exc), trace=traceback.format_exc()[-2000:])
        raise


if __name__ == "__main__":
    main()
