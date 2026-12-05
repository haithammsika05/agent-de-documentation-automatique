"""Page 9 — Fine-tuning LoRA (Unsloth/PEFT), export GGUF et Modelfile Ollama."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
import yaml

from frontend.components.data_loader import load_dataset_statistics
from frontend.components.i18n import t
from frontend.components.ui import render_hero, setup_page

setup_page("finetuning_title", icon="🧠")
render_hero(
    t("finetuning_title"),
    "Entraînement LoRA avec Unsloth / PEFT hors-ligne, export GGUF et exécution locale via Ollama.",
)

stats = load_dataset_statistics()
counts = stats.get("counts", {}) if stats else {}
sft_summary = stats.get("sft_summary", {}) if stats else {}

config_path = ROOT_DIR / "training" / "config.yaml"
modelfile_path = ROOT_DIR / "training" / "Modelfile"
cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}

c1, c2, c3, c4 = st.columns(4)
c1.metric("Modèle de base", cfg.get("base_model_hf", "Qwen/Qwen2.5-Coder-7B-Instruct"))
c2.metric("Exemples SFT disponibles", sft_summary.get("total_kept", counts.get("total_examples", 0)))
c3.metric("Modèle Ollama cible", cfg.get("ollama_model_name", "autodoc-coder"))

has_lora = (ROOT_DIR / "training" / "outputs" / "lora_autodoc").is_dir()
c4.metric("Statut entraînement", "Adaptateur prêt" if has_lora else "Prêt pour GPU (scripts disponibles)")

try:
    from training.train_lora import detect_training_environment

    env = detect_training_environment(probe_cuda=False)
    st.info(
        f"Bibliothèques détectées — PyTorch: `{env.get('torch')}` • "
        f"Unsloth: `{env['unsloth']}` • PEFT: `{env['peft']}` • TRL: `{env['trl']}`"
    )
    if st.button("🔍 Vérifier disponibilité GPU / CUDA"):
        cuda_env = detect_training_environment(probe_cuda=True)
        st.write(cuda_env)
except Exception:
    pass

col_cfg, col_mf = st.columns(2)
with col_cfg:
    st.subheader("Configuration (`training/config.yaml`)")
    st.json(cfg or {"status": "missing"})

with col_mf:
    st.subheader("`training/Modelfile` (Ollama)")
    if modelfile_path.is_file():
        st.code(modelfile_path.read_text(encoding="utf-8"), language="dockerfile")
    else:
        st.info("`training/Modelfile` absent.")

st.subheader("Commandes d'exécution")
st.code(
    "# 1. Vérifier le dataset SFT (sans GPU)\n"
    "python -m training.train_lora --dry-run\n\n"
    "# 2. Entraîner avec Unsloth ou PEFT\n"
    "python -m training.train_lora --config training/config.yaml\n\n"
    "# 3. Exporter en GGUF et créer le modèle Ollama\n"
    "python -m training.export_gguf --config training/config.yaml\n"
    "ollama create autodoc-coder -f training/Modelfile\n",
    language="bash",
)
