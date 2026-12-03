"""Page 9 — Fine-tuning (état réel du pipeline sans simulation)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.data_loader import load_dataset_statistics
from frontend.components.ui import render_hero, setup_page

setup_page("Fine-tuning", icon="🧠")
render_hero("Fine-tuning du modèle IA", "Configuration et état réel du pipeline d'entraînement (aucun résultat simulé).")

stats = load_dataset_statistics()
counts = stats.get("counts", {}) if stats else {}

c1, c2, c3 = st.columns(3)
c1.metric("Modèle de base", "Qwen 2.5 Coder 7B")
c2.metric("Exemples disponibles (D1–D5)", counts.get("total_examples", 0))
c3.metric("Statut entraînement", "Non exécuté (GPU requis)")

st.warning(
    "Le dossier `training/` (pipeline LoRA / QLoRA) n'est pas encore exécuté dans cet environnement. "
    "Conformément aux règles du projet, aucun entraînement fictif n'est simulé."
)

st.subheader("Configuration prévue")
st.json(
    {
        "base_model": "qwen2.5-coder:7b",
        "method": "LoRA / QLoRA",
        "dataset_split": {"train": "70%", "validation": "15%", "test_D5": "15%"},
        "ollama_endpoint": "http://localhost:11434",
    }
)
