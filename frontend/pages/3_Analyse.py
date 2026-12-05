"""Page 3 — Analyse du projet (statistiques backend réelles et RAG)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.backend_bridge import (
    BackendUnavailableError,
    analyze_project,
    ask_project_question,
    get_project_documentation,
)
from frontend.components.i18n import get_lang, t
from frontend.components.state import record_real_analysis
from frontend.components.ui import render_hero, setup_page

setup_page("analyze_title", icon="🔬")
render_hero(t("analyze_title"), t("app_subtitle"))

lang = get_lang()
backend_url = st.session_state["backend_url"]
imported = st.session_state.get("imported_projects", {})

if not imported:
    st.info(
        "Aucun projet importé. Rendez-vous sur la page **Importer un projet** pour commencer."
        if lang == "fr"
        else "No imported project yet. Go to **Import Project** first."
    )
else:
    project_ids = list(imported.keys())
    default_idx = (
        project_ids.index(st.session_state["current_project_id"])
        if st.session_state.get("current_project_id") in project_ids
        else 0
    )
    selected_id = st.selectbox(
        "Projet à analyser" if lang == "fr" else "Project to analyze",
        options=project_ids,
        index=default_idx,
        format_func=lambda pid: f"{imported[pid].get('project_name', pid)} ({pid})",
    )
    st.session_state["current_project_id"] = selected_id

    col_opt1, col_opt2 = st.columns([1, 1])
    with col_opt1:
        incremental_mode = st.checkbox(
            "Mode incrémental (ne retraiter que les fichiers modifiés)"
            if lang == "fr"
            else "Incremental mode (reprocess modified files only)",
            value=False,
        )
    with col_opt2:
        git_base_ref = st.text_input(
            "Référence git diff (optionnel, ex. HEAD~1 ou WORKING)"
            if lang == "fr"
            else "git diff base ref (optional, e.g. HEAD~1 or WORKING)",
            value="HEAD~1" if incremental_mode else "",
            disabled=not incremental_mode,
        ).strip()

    if st.button(f"🚀 {t('analyze_btn')}", type="primary"):
        progress_bar = st.progress(0)
        try:
            with st.status(
                "Analyse en cours sur le backend FastAPI..." if lang == "fr" else "Running analysis on FastAPI backend...",
                expanded=True,
            ) as status:
                progress_bar.progress(20)
                st.write("🔍 Scan arborescence, AST Python & tree-sitter JS/TS...")
                result = analyze_project(
                    backend_url,
                    selected_id,
                    incremental=incremental_mode,
                    git_base_ref=git_base_ref or None,
                )
                progress_bar.progress(75)
                st.write("📝 Génération README, Modules, OpenAPI 3 & Architecture Mermaid...")
                record_real_analysis(result)
                try:
                    doc_payload = get_project_documentation(backend_url, selected_id)
                    st.session_state["documentation_cache"][selected_id] = doc_payload
                except Exception:
                    pass
                st.session_state["discrepancies_cache"][selected_id] = result.get("discrepancies", [])
                progress_bar.progress(100)
                status.update(
                    label="Analyse terminée !" if lang == "fr" else "Analysis completed!",
                    state="complete",
                )
        except BackendUnavailableError as exc:
            progress_bar.empty()
            st.warning(str(exc))
        except Exception as exc:
            progress_bar.empty()
            st.error(f"Erreur d'analyse : {exc}")

    analysis = st.session_state.get("analysis_results", {}).get(selected_id)
    if analysis:
        stats = analysis.get("statistics", {})
        st.subheader("Résultats de l'analyse" if lang == "fr" else "Analysis Results")
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Fichiers analysés" if lang == "fr" else "Files Analyzed", stats.get("files_analyzed", 0))
        c2.metric("Fonctions détectées" if lang == "fr" else "Functions", stats.get("functions", 0))
        c3.metric("Classes détectées" if lang == "fr" else "Classes", stats.get("classes", 0))
        c4.metric("Endpoints détectés" if lang == "fr" else "Endpoints", stats.get("endpoints", 0))
        c5.metric("Temps (s)" if lang == "fr" else "Time (s)", analysis.get("processing_time_sec", 0.0))

        inc = analysis.get("incremental")
        if isinstance(inc, dict) and inc.get("enabled"):
            st.info(
                f"Mode incrémental (`{inc.get('strategy')}`) : "
                f"{inc.get('reprocessed_files', 0)} fichier(s) retraité(s), "
                f"{inc.get('reused_files', 0)} réutilisé(s) depuis le cache."
            )

        st.divider()
        st.subheader(f"💬 {t('analyze_rag_title')}")
        question = st.text_input(
            "Votre question sur le code source" if lang == "fr" else "Your question about the codebase",
            placeholder="Où se trouve UserService ?",
        ).strip()
        if st.button(t("analyze_rag_btn")):
            if len(question) < 2:
                st.warning("Veuillez saisir au moins 2 caractères." if lang == "fr" else "Enter at least 2 characters.")
            else:
                try:
                    rag_resp = ask_project_question(backend_url, selected_id, question)
                    st.markdown(f"**Réponse :** {rag_resp.get('answer', '')}")
                    sources = rag_resp.get("sources", [])
                    if sources:
                        st.caption("Sources citées :" if lang == "fr" else "Cited sources:")
                        for src in sources:
                            with st.expander(
                                f"{src.get('file_path')} (L{src.get('start_line')}–L{src.get('end_line')})"
                            ):
                                st.code(src.get("excerpt", ""), language="python")
                except BackendUnavailableError as exc:
                    st.warning(str(exc))
                except Exception as exc:
                    st.error(f"Erreur RAG : {exc}")
