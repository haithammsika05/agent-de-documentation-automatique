"""Dictionnaire bilingue Français / Anglais pour l'interface AutoDoc AI."""

from __future__ import annotations

import streamlit as st

TRANSLATIONS: dict[str, dict[str, str]] = {
    "fr": {
        "app_title": "AutoDoc AI — Intelligent Documentation Agent",
        "app_subtitle": "Agent intelligent de documentation automatique de projets logiciels",
        "sidebar_lang": "Langue / Language",
        "sidebar_theme": "Thème",
        "sidebar_backend": "Backend FastAPI",
        "sidebar_active_project": "Projet actif",
        "sidebar_no_project": "Aucun projet sélectionné",
        "sidebar_authors": "Partie 2 : Zakaria El Aimari • Partie 1 : Mohammed Haitham Msika",
        "home_title": "Accueil — AutoDoc AI",
        "home_intro": (
            "AutoDoc AI est une plateforme universitaire dédiée à l'analyse statique de projets logiciels "
            "Python (FastAPI, Flask) et à la génération automatique de documentation technique complète "
            "(README, modules Markdown, spécification OpenAPI 3.0.3, diagrammes d'architecture Mermaid) "
            "ainsi qu'à la détection des écarts entre le code et la documentation."
        ),
        "home_objectives_title": "Objectifs du projet",
        "home_features_title": "Fonctionnalités principales",
        "home_tech_title": "Technologies utilisées",
        "home_stats_title": "Statistiques réelles du système",
        "import_title": "Importation du projet",
        "import_desc": "Importez un projet logiciel par archive ZIP (<= 50 Mo), URL GitHub publique ou dossier local.",
        "import_tab_zip": "Archive ZIP",
        "import_tab_github": "URL GitHub",
        "import_tab_local": "Dossier local",
        "import_btn": "Importer le projet",
        "analyze_title": "Analyse du projet",
        "analyze_btn": "Lancer l'analyse",
        "analyze_rag_title": "Poser une question sur le projet (RAG)",
        "analyze_rag_btn": "Interroger le projet",
        "doc_title": "Documentation générée",
        "doc_download": "Télécharger",
        "diff_title": "Détection des écarts code / documentation",
        "diff_filter_type": "Filtrer par catégorie d'écart",
        "diff_filter_file": "Filtrer par fichier",
        "diff_filter_status": "Filtrer par statut",
        "dashboard_title": "Tableau de bord (Dashboard)",
        "dashboard_empty": "Aucun projet analysé pour le moment. Importez et analysez un projet pour afficher des métriques réelles.",
        "dataset_title": "Explorateur du Dataset & Data Card",
        "rag_title": "Assistant IA (Chat RAG avec citations)",
        "finetuning_title": "Fine-tuning LoRA & Modelfile Ollama",
        "eval_title": "Évaluation Comparative des Modèles",
        "history_title": "Historique des analyses",
        "settings_title": "Paramètres",
        "no_analysis_yet": "Aucune analyse disponible pour ce projet. Lancez d'abord l'analyse dans la page Analyse.",
    },
    "en": {
        "app_title": "AutoDoc AI — Intelligent Documentation Agent",
        "app_subtitle": "Intelligent Automated Software Documentation Agent",
        "sidebar_lang": "Language / Langue",
        "sidebar_theme": "Theme",
        "sidebar_backend": "FastAPI Backend",
        "sidebar_active_project": "Active Project",
        "sidebar_no_project": "No project selected",
        "sidebar_authors": "Part 2: Zakaria El Aimari • Part 1: Mohammed Haitham Msika",
        "home_title": "Home — AutoDoc AI",
        "home_intro": (
            "AutoDoc AI is a university platform dedicated to static analysis of Python software projects "
            "(FastAPI, Flask), automated generation of comprehensive technical documentation "
            "(README, Markdown modules, OpenAPI 3.0.3 specs, Mermaid architecture diagrams), "
            "and detection of discrepancies between source code and documentation."
        ),
        "home_objectives_title": "Project Objectives",
        "home_features_title": "Core Features",
        "home_tech_title": "Technology Stack",
        "home_stats_title": "Real System Statistics",
        "import_title": "Import Project",
        "import_desc": "Import a software project via ZIP archive (<= 50 MB), public GitHub URL, or local directory.",
        "import_tab_zip": "ZIP Archive",
        "import_tab_github": "GitHub URL",
        "import_tab_local": "Local Folder",
        "import_btn": "Import Project",
        "analyze_title": "Project Analysis",
        "analyze_btn": "Run Analysis",
        "analyze_rag_title": "Ask a Question About the Project (RAG)",
        "analyze_rag_btn": "Ask Project",
        "doc_title": "Generated Documentation",
        "doc_download": "Download",
        "diff_title": "Code / Documentation Discrepancies",
        "diff_filter_type": "Filter by discrepancy type",
        "diff_filter_file": "Filter by file",
        "diff_filter_status": "Filter by status",
        "dashboard_title": "Analytics Dashboard",
        "dashboard_empty": "No project analyzed yet. Import and analyze a project to display real metrics.",
        "dataset_title": "Dataset Explorer & Data Card",
        "rag_title": "AI Assistant (RAG Chat with Citations)",
        "finetuning_title": "LoRA Fine-Tuning & Ollama Modelfile",
        "eval_title": "Comparative Model Evaluation",
        "history_title": "Analysis History",
        "settings_title": "Settings",
        "no_analysis_yet": "No analysis available for this project yet. Run analysis first on the Analysis page.",
    },
}


def get_lang() -> str:
    """Retourne le code langue actif ('fr' par défaut ou 'en')."""
    lang = st.session_state.get("lang", "fr")
    return lang if lang in TRANSLATIONS else "fr"


def t(key: str) -> str:
    """Traduit une clé selon la langue active."""
    lang = get_lang()
    return TRANSLATIONS.get(lang, TRANSLATIONS["fr"]).get(key, key)
