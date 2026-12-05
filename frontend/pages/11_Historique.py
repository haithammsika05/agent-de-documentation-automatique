"""Page 11 — Historique des analyses de projets."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import streamlit as st

from frontend.components.i18n import t
from frontend.components.ui import render_hero, setup_page

setup_page("history_title", icon="🕒")
render_hero(t("history_title"), "Consultez et filtrez les analyses réalisées durant la session.")

history = st.session_state.get("analysis_history", [])
if not history:
    st.info("Aucune analyse enregistrée pour le moment. Lancez une analyse depuis la page **Analyse**.")
    st.stop()

df = pd.DataFrame(history)
search = st.text_input("Rechercher par nom de projet ou ID")
if search:
    mask = df.apply(lambda row: search.lower() in str(row.to_dict()).lower(), axis=1)
    df = df[mask]

st.dataframe(df, width="stretch")
