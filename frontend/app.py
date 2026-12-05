"""Point d'entrée principal de l'application Streamlit AutoDoc AI."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.backend_bridge import BackendUnavailableError, check_health
from frontend.components.data_loader import load_dataset_statistics
from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

setup_page("app_title", icon="📘")
render_hero(t("app_title"), t("app_subtitle"))

lang = get_lang()

if lang == "fr":
    st.markdown(
        """
        Bienvenue dans l'interface **AutoDoc AI**. Utilisez le menu latéral pour naviguer entre les 12 pages :

        1. **Accueil** — Présentation, objectifs, stack technique et statistiques réelles.
        2. **Importer un projet** — Import ZIP sécurisé, URL GitHub ou dossier local.
        3. **Analyse** — Analyse complète ou incrémentale (`git diff`) via AST Python & `tree-sitter` JS/TS.
        4. **Documentation / Résultats** — Onglets Documentation, OpenAPI type Swagger, README avant/après avec diff, Architecture Mermaid + exports Markdown/HTML/PDF/OpenAPI.
        5. **Écarts** — Tableau filtrable des écarts code/documentation (`coherent`, `missing`, `obsolete`, `incorrect`).
        6. **Dashboard** — Indicateurs globaux et historique des analyses réelles.
        7. **Dataset** — Génération, validation, aperçu et téléchargement JSONL (D1–D5 & SFT).
        8. **Assistant IA (RAG)** — Chat avec citations fichier et ligne.
        9. **Fine-tuning** — Configuration LoRA (Unsloth/PEFT), export GGUF et `Modelfile` Ollama.
        10. **Évaluation** — Comparaison base vs affiné (OpenAPI, ROUGE-L, BERTScore, fidélité, F1 écarts).
        11. **Historique** & **12. Paramètres** — Suivi et configuration backend/Ollama.
        """
    )
else:
    st.markdown(
        """
        Welcome to the **AutoDoc AI** interface. Use the sidebar menu to navigate across the 12 pages:

        1. **Home** — Project overview, objectives, tech stack, and real statistics.
        2. **Import Project** — Secure ZIP upload, GitHub URL, or local directory.
        3. **Analysis** — Full or incremental (`git diff`) analysis via Python AST & `tree-sitter` JS/TS.
        4. **Documentation / Results** — Documentation, Swagger-style OpenAPI, README before/after diff, Mermaid architecture + Markdown/HTML/PDF/OpenAPI exports.
        5. **Discrepancies** — Filterable table of code/documentation discrepancies.
        6. **Dashboard** — Real metrics and analysis history.
        7. **Dataset** — Generation, statistics, preview, and JSONL download (D1–D5 & SFT).
        8. **AI Assistant (RAG)** — Grounded chat with file and line citations.
        9. **Fine-tuning** — LoRA (Unsloth/PEFT) config, GGUF export, and Ollama `Modelfile`.
        10. **Evaluation** — Base vs fine-tuned comparison (OpenAPI, ROUGE-L, BERTScore, faithfulness, discrepancy F1).
        11. **History** & **12. Settings** — History tracking and backend configuration.
        """
    )

col1, col2 = st.columns([1, 2])
with col1:
    if st.button("🔌 Tester la connexion backend" if lang == "fr" else "🔌 Test backend connection"):
        try:
            health = check_health(st.session_state["backend_url"])
            st.success(f"Backend OK : {health.get('app')} v{health.get('version')} ({health.get('status')})")
        except BackendUnavailableError as exc:
            st.warning(str(exc))
        except Exception as exc:
            st.error(f"Erreur backend : {exc}")

with col2:
    stats = load_dataset_statistics()
    if stats:
        counts = stats.get("counts", {})
        history = st.session_state.get("analysis_history", [])
        m1, m2, m3 = st.columns(3)
        m1.metric("Exemples Dataset (D1–D5)" if lang == "fr" else "Dataset Examples (D1–D5)", counts.get("total_examples", 0))
        m2.metric("Dépôts D2" if lang == "fr" else "D2 Repositories", counts.get("D2_projects", 0))
        m3.metric("Projets analysés" if lang == "fr" else "Analyzed Projects", len(history))
