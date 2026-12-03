"""Page 7 — Dataset : statistiques réelles D1..D5, graphiques et Data Card."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from frontend.components.data_loader import (
    SUBDATASETS,
    load_data_card_markdown,
    load_dataset_statistics,
    load_subdataset_rows,
)
from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

setup_page("dataset_title", icon="🗂️")
render_hero(t("dataset_title"), t("app_subtitle"))

lang = get_lang()
stats = load_dataset_statistics()

if not stats:
    st.warning("`dataset/dataset_statistics.json` introuvable. Exécutez `validate_data.py`." if lang == "fr" else "`dataset/dataset_statistics.json` not found.")
else:
    counts = stats.get("counts", {})
    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("D1 (Code/Docstrings)", counts.get("D1_code_docstrings", 0))
    m2.metric("D2 (Projets)", counts.get("D2_projects", 0))
    m3.metric("D3 (API/OpenAPI)", counts.get("D3_api_openapi", 0))
    m4.metric("D4 (Écarts)" if lang == "fr" else "D4 (Discrepancies)", counts.get("D4_anomalies", 0))
    m5.metric("D5 (Test)", counts.get("D5_test", 0))

    st.divider()
    c1, c2, c3 = st.columns(3)

    with c1:
        st.subheader("Langages (D1–D4)" if lang == "fr" else "Languages (D1–D4)")
        langs = stats.get("languages", {})
        fig, ax = plt.subplots(figsize=(4.5, 3.2))
        ax.bar(list(langs.keys()), list(langs.values()), color="#0284c7")
        ax.set_ylabel("Exemples" if lang == "fr" else "Samples")
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    with c2:
        st.subheader("Labels D4" if lang == "fr" else "D4 Labels")
        labels = stats.get("d4_labels", {})
        fig2, ax2 = plt.subplots(figsize=(4.5, 3.2))
        ax2.bar(list(labels.keys()), list(labels.values()), color=["#16a34a", "#f59e0b", "#ea580c", "#dc2626"])
        plt.tight_layout()
        st.pyplot(fig2)
        plt.close(fig2)

    with c3:
        st.subheader("Splits (Train / Val / Test)")
        splits = stats.get("splits_total_d1_to_d4", {})
        fig3, ax3 = plt.subplots(figsize=(4.5, 3.2))
        ax3.pie(
            list(splits.values()),
            labels=list(splits.keys()),
            autopct="%1.1f%%",
            colors=["#2563eb", "#0ea5e9", "#64748b"],
        )
        plt.tight_layout()
        st.pyplot(fig3)
        plt.close(fig3)

    st.divider()
    st.subheader("Aperçu des sous-datasets" if lang == "fr" else "Sub-dataset Preview")
    selected_ds = st.selectbox("Sous-dataset" if lang == "fr" else "Sub-dataset", options=list(SUBDATASETS.keys()))
    rows = load_subdataset_rows(selected_ds, limit=50)
    if rows:
        preview_cols = [c for c in ["id", "repo", "license", "language", "framework", "symbol", "endpoint_path", "label", "split", "is_synthetic"] if c in rows[0]]
        st.dataframe(pd.DataFrame(rows)[preview_cols], use_container_width=True, hide_index=True)

    with st.expander("📘 Data Card (`dataset/data_card.md`)"):
        st.markdown(load_data_card_markdown())
