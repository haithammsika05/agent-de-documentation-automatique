"""Fine-tuning LoRA (Unsloth prioritaire, fallback PEFT/TRL) sur le dataset SFT AutoDoc AI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "training" / "config.yaml"

SYSTEM_PROMPT = (
    "Tu es AutoDoc AI, un assistant spécialisé en documentation logicielle. "
    "Documente uniquement les éléments extraits par l'analyse statique, "
    "cite les fichiers et lignes, et respecte strictement OpenAPI 3."
)


def load_training_config(config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    """Charge `training/config.yaml`."""
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def load_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    """Charge un fichier JSONL `(instruction, input, output)`."""
    if not path.is_file():
        raise FileNotFoundError(f"Fichier SFT introuvable : {path}")
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def format_instruction_sample(sample: dict[str, Any]) -> str:
    """Formate une paire `(instruction, input, output)` au template ChatML/Qwen."""
    instruction = str(sample.get("instruction", "")).strip()
    inp = str(sample.get("input", "")).strip()
    out = str(sample.get("output", "")).strip()
    return (
        f"<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n"
        f"<|im_start|>user\n{instruction}\n\n{inp}<|im_end|>\n"
        f"<|im_start|>assistant\n{out}<|im_end|>"
    )


def detect_training_environment(probe_cuda: bool = True) -> dict[str, Any]:
    """Détecte les bibliothèques disponibles (`torch`, `unsloth`, `peft`, `trl`, GPU CUDA)."""
    import importlib.util

    env: dict[str, Any] = {
        "torch": importlib.util.find_spec("torch") is not None,
        "cuda_available": False,
        "gpu_name": None,
        "unsloth": importlib.util.find_spec("unsloth") is not None,
        "peft": importlib.util.find_spec("peft") is not None,
        "trl": importlib.util.find_spec("trl") is not None,
    }
    if probe_cuda and env["torch"]:
        try:
            import torch

            env["cuda_available"] = bool(torch.cuda.is_available())
            if env["cuda_available"]:
                env["gpu_name"] = torch.cuda.get_device_name(0)
        except Exception:
            pass
    return env


def dry_run_validate(config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    """Valide les données SFT, le formatage et l'environnement sans lancer l'entraînement GPU."""
    cfg = load_training_config(config_path)
    train_path = PROJECT_ROOT / cfg["dataset"]["train_file"]
    val_path = PROJECT_ROOT / cfg["dataset"]["validation_file"]
    train_rows = load_jsonl_rows(train_path)
    val_rows = load_jsonl_rows(val_path)

    sample_formatted = format_instruction_sample(train_rows[0]) if train_rows else ""
    env = detect_training_environment()
    backend_selected = "unsloth" if env["unsloth"] else ("peft" if (env["peft"] and env["trl"]) else "unavailable")

    return {
        "status": "dry_run_ok",
        "backend_selected": backend_selected,
        "train_samples": len(train_rows),
        "validation_samples": len(val_rows),
        "sample_preview_chars": len(sample_formatted),
        "environment": env,
        "output_dir": str(PROJECT_ROOT / cfg["training"]["output_dir"]),
    }


def run_lora_training(config_path: Path = DEFAULT_CONFIG, prefer_unsloth: bool = True) -> dict[str, Any]:
    """Exécute l'affinage LoRA avec Unsloth (prioritaire) ou HuggingFace PEFT + TRL."""
    cfg = load_training_config(config_path)
    train_rows = load_jsonl_rows(PROJECT_ROOT / cfg["dataset"]["train_file"])
    val_rows = load_jsonl_rows(PROJECT_ROOT / cfg["dataset"]["validation_file"])

    from datasets import Dataset
    from transformers import TrainingArguments
    from trl import SFTTrainer

    train_ds = Dataset.from_list([{"text": format_instruction_sample(r)} for r in train_rows])
    val_ds = Dataset.from_list([{"text": format_instruction_sample(r)} for r in val_rows])

    out_dir = PROJECT_ROOT / cfg["training"]["output_dir"]
    out_dir.mkdir(parents=True, exist_ok=True)
    lora_cfg = cfg["lora"]
    tr_cfg = cfg["training"]
    env = detect_training_environment()

    used_backend = "peft"
    if prefer_unsloth and env["unsloth"]:
        from unsloth import FastLanguageModel

        used_backend = "unsloth"
        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=cfg["base_model_unsloth"],
            max_seq_length=int(tr_cfg["max_seq_length"]),
            load_in_4bit=True,
        )
        model = FastLanguageModel.get_peft_model(
            model,
            r=int(lora_cfg["r"]),
            lora_alpha=int(lora_cfg["lora_alpha"]),
            lora_dropout=float(lora_cfg["lora_dropout"]),
            target_modules=list(lora_cfg["target_modules"]),
            bias="none",
        )
    else:
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer

        model_name = cfg["base_model_hf"]
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        dtype = torch.float16 if env["cuda_available"] else torch.float32
        base_model = AutoModelForCausalLM.from_pretrained(model_name, torch_dtype=dtype)
        peft_config = LoraConfig(
            r=int(lora_cfg["r"]),
            lora_alpha=int(lora_cfg["lora_alpha"]),
            lora_dropout=float(lora_cfg["lora_dropout"]),
            target_modules=list(lora_cfg["target_modules"]),
            task_type="CAUSAL_LM",
        )
        model = get_peft_model(base_model, peft_config)

    args = TrainingArguments(
        output_dir=str(out_dir),
        num_train_epochs=int(tr_cfg["num_train_epochs"]),
        per_device_train_batch_size=int(tr_cfg["per_device_train_batch_size"]),
        gradient_accumulation_steps=int(tr_cfg["gradient_accumulation_steps"]),
        learning_rate=float(tr_cfg["learning_rate"]),
        warmup_steps=int(tr_cfg["warmup_steps"]),
        logging_steps=int(tr_cfg["logging_steps"]),
        eval_strategy="epoch",
        save_strategy="epoch",
        seed=int(tr_cfg["seed"]),
        fp16=env["cuda_available"],
        report_to="none",
    )

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        dataset_text_field="text",
        max_seq_length=int(tr_cfg["max_seq_length"]),
        args=args,
    )
    trainer.train()
    model.save_pretrained(str(out_dir))
    tokenizer.save_pretrained(str(out_dir))

    meta = {
        "backend": used_backend,
        "train_samples": len(train_rows),
        "validation_samples": len(val_rows),
        "output_dir": str(out_dir),
    }
    (out_dir / "training_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tuning LoRA AutoDoc AI (Unsloth / PEFT).")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--dry-run", action="store_true", help="Valide dataset et config sans entraînement GPU.")
    parser.add_argument("--no-unsloth", action="store_true", help="Force l'utilisation de PEFT/TRL standard.")
    args = parser.parse_args()

    if args.dry_run:
        print(json.dumps(dry_run_validate(args.config), indent=2, ensure_ascii=False))
        return
    res = run_lora_training(args.config, prefer_unsloth=not args.no_unsloth)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
