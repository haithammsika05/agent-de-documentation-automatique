"""Page 10 — Évaluation réelle des modèles (ROUGE, BERTScore, Couverture, Incohérences)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.ui import render_hero, setup_page

setup_page("Évaluation", icon="📈")
render_hero("Évaluation des modèles", "Métriques réelles calculées dans `evaluation/results/`.")

RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
if not RESULTS_DIR.exists():
    st.info("Aucun résultat d'évaluation trouvé dans `evaluation/results/`.")
    st.stop()

json_files = sorted(RESULTS_DIR.glob("*.json"))
png_files = sorted(RESULTS_DIR.glob("*.png"))

if json_files:
    st.subheader("Résultats chiffrés (JSON)")
    for jf in json_files:
        with st.expander(f"📄 {jf.name}", expanded=(jf.name == "rouge_results.json")):
            try:
                st.json(json.loads(jf.read_text(encoding="utf-8")))
            except Exception as exc:
                st.error(f"Erreur de lecture {jf.name} : {exc}")

if png_files:
    st.subheader("Graphiques comparatifs")
    cols = st.columns(2)
    for idx, pf in enumerate(png_files):
        cols[idx % 2].image(str(pf), caption=pf.name, use_container_width=True)
