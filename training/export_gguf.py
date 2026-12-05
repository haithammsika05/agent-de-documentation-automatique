"""Export du modèle LoRA affiné au format GGUF et génération du Modelfile pour Ollama."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from training.train_lora import DEFAULT_CONFIG, SYSTEM_PROMPT, load_training_config

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODELFILE = PROJECT_ROOT / "training" / "Modelfile"


def build_modelfile_content(gguf_relative_path: str = "./outputs/gguf/autodoc-q4_k_m.gguf") -> str:
    """Construit le contenu d'un `Modelfile` prêt pour `ollama create`."""
    return (
        f"# Modelfile Ollama pour AutoDoc AI\n"
        f"# Exécuter : ollama create autodoc-coder -f training/Modelfile\n"
        f"# Note : Ollama exécute le modèle quantifié ; l'entraînement LoRA est effectué avec Unsloth/PEFT.\n\n"
        f"FROM {gguf_relative_path}\n\n"
        f'SYSTEM """{SYSTEM_PROMPT}"""\n\n'
        f"PARAMETER temperature 0.1\n"
        f"PARAMETER top_p 0.9\n"
        f"PARAMETER num_ctx 4096\n"
        f"PARAMETER stop <|im_end|>\n\n"
        'TEMPLATE """{{- if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{- end }}\n'
        '<|im_start|>user\n{{ .Prompt }}<|im_end|>\n<|im_start|>assistant\n"""\n'
    )


def write_modelfile(
    modelfile_path: Path = DEFAULT_MODELFILE,
    gguf_relative_path: str = "./outputs/gguf/autodoc-q4_k_m.gguf",
) -> Path:
    """Écrit le fichier `training/Modelfile`."""
    modelfile_path.parent.mkdir(parents=True, exist_ok=True)
    modelfile_path.write_text(build_modelfile_content(gguf_relative_path), encoding="utf-8")
    return modelfile_path


def export_to_gguf(
    config_path: Path = DEFAULT_CONFIG,
    llama_cpp_converter: Path | None = None,
    generate_modelfile_only: bool = False,
) -> dict[str, Any]:
    """Fusionne l'adaptateur LoRA et exporte au format GGUF (via Unsloth ou llama.cpp)."""
    cfg = load_training_config(config_path)
    export_cfg = cfg["export"]
    lora_dir = PROJECT_ROOT / cfg["training"]["output_dir"]
    merged_dir = PROJECT_ROOT / export_cfg["merged_dir"]
    gguf_dir = PROJECT_ROOT / export_cfg["gguf_dir"]
    gguf_filename = export_cfg["gguf_filename"]
    quant = export_cfg["quantization"]
    gguf_path = gguf_dir / gguf_filename
    rel_gguf = f"./{gguf_path.relative_to(PROJECT_ROOT / 'training').as_posix()}"

    modelfile_path = write_modelfile(DEFAULT_MODELFILE, gguf_relative_path=rel_gguf)
    if generate_modelfile_only:
        return {
            "status": "modelfile_generated",
            "modelfile": str(modelfile_path),
            "expected_gguf": str(gguf_path),
            "ollama_command": f"ollama create {cfg['ollama_model_name']} -f training/Modelfile",
        }

    if not lora_dir.is_dir():
        raise FileNotFoundError(
            f"Adaptateur LoRA introuvable dans {lora_dir}. Lancez d'abord `python -m training.train_lora`."
        )

    gguf_dir.mkdir(parents=True, exist_ok=True)

    # Voie 1 : Unsloth (export GGUF natif)
    try:
        from unsloth import FastLanguageModel

        model, tokenizer = FastLanguageModel.from_pretrained(
            model_name=str(lora_dir),
            max_seq_length=int(cfg["training"]["max_seq_length"]),
            load_in_4bit=True,
        )
        model.save_pretrained_gguf(str(gguf_dir), tokenizer, quantization_method=quant)
        return {
            "status": "exported_unsloth_gguf",
            "gguf_dir": str(gguf_dir),
            "modelfile": str(modelfile_path),
            "ollama_command": f"ollama create {cfg['ollama_model_name']} -f training/Modelfile",
        }
    except ImportError:
        pass

    # Voie 2 : PEFT merge_and_unload + convert_hf_to_gguf.py (llama.cpp)
    from peft import AutoPeftModelForCausalLM
    from transformers import AutoTokenizer

    merged_dir.mkdir(parents=True, exist_ok=True)
    model = AutoPeftModelForCausalLM.from_pretrained(str(lora_dir))
    merged = model.merge_and_unload()
    merged.save_pretrained(str(merged_dir))
    AutoTokenizer.from_pretrained(str(lora_dir)).save_pretrained(str(merged_dir))

    converter = llama_cpp_converter or Path(shutil.which("convert_hf_to_gguf.py") or "")
    if converter and converter.is_file():
        subprocess.run(
            [sys.executable, str(converter), str(merged_dir), "--outfile", str(gguf_path), "--outtype", quant],
            check=True,
        )
        status = "exported_llama_cpp_gguf"
    else:
        status = "merged_hf_ready_awaiting_llama_cpp_converter"

    return {
        "status": status,
        "merged_dir": str(merged_dir),
        "gguf_path": str(gguf_path),
        "modelfile": str(modelfile_path),
        "ollama_command": f"ollama create {cfg['ollama_model_name']} -f training/Modelfile",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Export GGUF et génération Modelfile pour Ollama.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--llama-cpp-converter", type=Path, default=None)
    parser.add_argument("--generate-modelfile", action="store_true")
    args = parser.parse_args()

    res = export_to_gguf(
        config_path=args.config,
        llama_cpp_converter=args.llama_cpp_converter,
        generate_modelfile_only=args.generate_modelfile,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
