"""Page 1 — Accueil : présentation, objectifs, fonctionnalités, technologies et statistiques réelles."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.data_loader import load_dataset_statistics
from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

setup_page("home_title", icon="🏠")
render_hero(t("home_title"), t("app_title"))

lang = get_lang()
st.write(t("home_intro"))

col_obj, col_feat = st.columns(2)

with col_obj:
    st.subheader(f"🎯 {t('home_objectives_title')}")
    if lang == "fr":
        st.markdown(
            """
            - Automatiser la génération de documentation fiable pour les dépôts Python (FastAPI, Flask).
            - Détecter automatiquement les écarts entre le code source réel et la documentation existante.
            - Construire un dataset open source tracé et nettoyé (`D1` à `D5`) sans fuite de données.
            - Évaluer objectivement la qualité avec **ROUGE-L**, **BERTScore**, **Précision / Rappel / F1** et la **couverture documentaire**.
            """
        )
    else:
        st.markdown(
            """
            - Automate reliable documentation generation for Python repositories (FastAPI, Flask).
            - Automatically detect discrepancies between source code and existing documentation.
            - Build a clean, license-verified open-source dataset (`D1`–`D5`) with zero project leakage.
            - Objectively evaluate system quality using **ROUGE-L**, **BERTScore**, **Precision / Recall / F1**, and **documentation coverage**.
            """
        )

with col_feat:
    st.subheader(f"⚙️ {t('home_features_title')}")
    if lang == "fr":
        st.markdown(
            """
            - **Import multi-source sécurisé** : Archive ZIP (protection Zip Slip), URL GitHub ou dossier local.
            - **Analyse statique sans exécution** : AST Python, classes, fonctions et endpoints FastAPI/Flask.
            - **Documentation complète** : `README.md`, `modules.md`, `openapi.yaml`/`json`, diagramme **Mermaid**.
            - **Détection d'écarts & RAG** : identification des éléments `missing` / `obsolete` et questions sourcées.
            """
        )
    else:
        st.markdown(
            """
            - **Secure multi-source import**: ZIP archive (Zip Slip protection), GitHub URL, or local folder.
            - **Static analysis without execution**: Python AST, classes, functions, and FastAPI/Flask endpoints.
            - **Complete documentation**: `README.md`, `modules.md`, `openapi.yaml`/`json`, and **Mermaid** diagrams.
            - **Discrepancy detection & RAG**: detection of `missing` / `obsolete` items and grounded Q&A.
            """
        )

st.subheader(f"🧰 {t('home_tech_title')}")
tech_cols = st.columns(4)
tech_cols[0].info("**Frontend**\n\nStreamlit • Pandas • Matplotlib • Swagger UI • HTML/PDF")
tech_cols[1].info("**Backend & IA Locale**\n\nFastAPI • AST Python • tree-sitter JS/TS • Ollama")
tech_cols[2].info("**Dataset & Fine-tuning**\n\nJSONL (D1–D5 & SFT) • repos.yaml • Unsloth / PEFT • GGUF")
tech_cols[3].info("**Évaluation**\n\nOpenAPI 3 • ROUGE-L • BERTScore • Fidélité • F1 • Pytest")

st.divider()
st.subheader(f"📊 {t('home_stats_title')}")

stats = load_dataset_statistics()
history = st.session_state.get("analysis_history", [])
total_files_analyzed = sum(int(h.get("files_analyzed", 0)) for h in history)
total_discrepancies = sum(int(h.get("discrepancies_count", 0)) for h in history)

c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "Projets analysés (réels)" if lang == "fr" else "Analyzed Projects (real)",
    len(history),
)
c2.metric(
    "Fichiers analysés" if lang == "fr" else "Files Analyzed",
    total_files_analyzed,
)
c3.metric(
    "Écarts détectés" if lang == "fr" else "Discrepancies Found",
    total_discrepancies,
)
c4.metric(
    "Exemples Dataset (D1–D5)" if lang == "fr" else "Dataset Samples (D1–D5)",
    stats.get("counts", {}).get("total_examples", 0) if stats else 0,
)
