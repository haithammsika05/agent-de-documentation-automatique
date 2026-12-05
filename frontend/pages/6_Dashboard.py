"""Page 6 — Dashboard : indicateurs réels, couverture documentaire et historique des analyses."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

setup_page("dashboard_title", icon="📈")
render_hero(t("dashboard_title"), t("app_subtitle"))

lang = get_lang()
history = st.session_state.get("analysis_history", [])

if not history:
    st.info(t("dashboard_empty"))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Projets analysés" if lang == "fr" else "Analyzed Projects", 0)
    c2.metric("Fichiers" if lang == "fr" else "Files", 0)
    c3.metric("Fonctions / Classes" if lang == "fr" else "Functions / Classes", "0 / 0")
    c4.metric("Écarts" if lang == "fr" else "Discrepancies", 0)
else:
    df_hist = pd.DataFrame(history)

    total_projects = len(df_hist)
    total_files = int(df_hist["files_analyzed"].sum())
    total_functions = int(df_hist["functions"].sum())
    total_classes = int(df_hist["classes"].sum())
    total_endpoints = int(df_hist["endpoints"].sum())
    total_discrepancies = int(df_hist["discrepancies_count"].sum())

    valid_cov = df_hist["coverage_pct"].dropna()
    avg_coverage = f"{valid_cov.mean():.1f} %" if len(valid_cov) > 0 else "N/A"

    r1 = st.columns(4)
    r1[0].metric("Projets analysés" if lang == "fr" else "Analyzed Projects", total_projects)
    r1[1].metric("Fichiers analysés" if lang == "fr" else "Files Analyzed", total_files)
    r1[2].metric("Fonctions" if lang == "fr" else "Functions", total_functions)
    r1[3].metric("Classes", total_classes)

    r2 = st.columns(3)
    r2[0].metric("Endpoints", total_endpoints)
    r2[1].metric("Couverture documentaire" if lang == "fr" else "Documentation Coverage", avg_coverage)
    r2[2].metric("Écarts détectés" if lang == "fr" else "Discrepancies", total_discrepancies)

    st.divider()
    ch1, ch2 = st.columns(2)

    with ch1:
        st.subheader("Éléments détectés par projet" if lang == "fr" else "Detected Elements per Project")
        fig, ax = plt.subplots(figsize=(6, 3.6))
        plot_df = df_hist.set_index("project_name")[["functions", "classes", "endpoints", "discrepancies_count"]]
        plot_df.plot(kind="bar", ax=ax)
        ax.set_ylabel("Nombre" if lang == "fr" else "Count")
        ax.set_xlabel("")
        plt.xticks(rotation=20, ha="right")
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    with ch2:
        st.subheader("Couverture documentaire (%)" if lang == "fr" else "Documentation Coverage (%)")
        cov_df = df_hist.dropna(subset=["coverage_pct"])
        if cov_df.empty:
            st.info("Aucune donnée de couverture calculable." if lang == "fr" else "No coverage data available.")
        else:
            fig2, ax2 = plt.subplots(figsize=(6, 3.6))
            ax2.bar(cov_df["project_name"], cov_df["coverage_pct"], color="#0284c7")
            ax2.set_ylim(0, 105)
            ax2.set_ylabel("%")
            plt.xticks(rotation=20, ha="right")
            plt.tight_layout()
            st.pyplot(fig2)
            plt.close(fig2)

    st.divider()
    st.subheader("Historique réel des analyses" if lang == "fr" else "Real Analysis History")
    st.dataframe(df_hist, width="stretch", hide_index=True)
