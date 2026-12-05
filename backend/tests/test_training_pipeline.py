"""Tests unitaires pour le module `training/` (configuration, dry-run SFT, export Modelfile)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from training.export_gguf import build_modelfile_content, export_to_gguf  # noqa: E402
from training.train_lora import dry_run_validate, format_instruction_sample  # noqa: E402


def test_training_dry_run_on_sft_dataset() -> None:
    """Vérifie le dry-run LoRA sur `dataset/sft/train.jsonl` et `validation.jsonl`."""
    res = dry_run_validate(ROOT_DIR / "training" / "config.yaml")
    assert res["status"] == "dry_run_ok"
    assert res["train_samples"] > 0
    assert res["validation_samples"] > 0
    assert res["sample_preview_chars"] > 20


def test_format_instruction_and_modelfile() -> None:
    """Vérifie le formatage ChatML et la génération du Modelfile pour `ollama create`."""
    formatted = format_instruction_sample(
        {"instruction": "Documenter", "input": "def f(): pass", "output": "Fonction f."}
    )
    assert "<|im_start|>user" in formatted
    assert "<|im_start|>assistant" in formatted

    mf = build_modelfile_content("./outputs/gguf/autodoc-q4_k_m.gguf")
    assert "FROM ./outputs/gguf/autodoc-q4_k_m.gguf" in mf
    assert "PARAMETER temperature 0.1" in mf

    export_res = export_to_gguf(generate_modelfile_only=True)
    assert export_res["status"] == "modelfile_generated"
    assert "ollama create autodoc-coder" in export_res["ollama_command"]
