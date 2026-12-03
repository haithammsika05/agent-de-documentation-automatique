"""Page 4 — Documentation générée (README, Markdown, OpenAPI, Mermaid) et téléchargement."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.backend_bridge import (
    BackendUnavailableError,
    get_project_documentation,
)
from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, render_mermaid_from_markdown, setup_page

setup_page("doc_title", icon="📄")
render_hero(t("doc_title"), t("app_subtitle"))

lang = get_lang()
backend_url = st.session_state["backend_url"]
project_id = st.session_state.get("current_project_id")

if not project_id:
    st.info(t("no_analysis_yet"))
else:
    doc_cache = st.session_state.get("documentation_cache", {})
    if project_id not in doc_cache:
        if st.button("🔄 Charger depuis le backend" if lang == "fr" else "🔄 Load from backend"):
            try:
                doc_cache[project_id] = get_project_documentation(backend_url, project_id)
                st.rerun()
            except BackendUnavailableError as exc:
                st.warning(str(exc))
            except Exception as exc:
                st.error(f"Erreur : {exc}")
        else:
            st.info(t("no_analysis_yet"))
    else:
        payload = doc_cache[project_id]
        content = payload.get("content", {})
        readme_text = content.get("readme", "")
        modules_text = content.get("modules", "")
        openapi_yaml = content.get("openapi_yaml", "")
        openapi_json = content.get("openapi_json", "")
        arch_text = content.get("architecture", "")

        tab_readme, tab_md, tab_openapi, tab_mermaid = st.tabs(
            ["README.md", "Documentation Markdown", "OpenAPI", "Architecture Mermaid"]
        )

        with tab_readme:
            st.download_button(
                f"⬇️ {t('doc_download')} README.md",
                data=readme_text,
                file_name="README.md",
                mime="text/markdown",
            )
            st.markdown(readme_text)

        with tab_md:
            st.download_button(
                f"⬇️ {t('doc_download')} modules.md",
                data=modules_text,
                file_name="modules.md",
                mime="text/markdown",
            )
            st.markdown(modules_text)

        with tab_openapi:
            c1, c2 = st.columns(2)
            with c1:
                st.download_button(
                    f"⬇️ {t('doc_download')} openapi.yaml",
                    data=openapi_yaml,
                    file_name="openapi.yaml",
                    mime="application/x-yaml",
                )
            with c2:
                st.download_button(
                    f"⬇️ {t('doc_download')} openapi.json",
                    data=openapi_json,
                    file_name="openapi.json",
                    mime="application/json",
                )
            fmt = st.radio("Format", ["YAML", "JSON"], horizontal=True)
            if fmt == "YAML":
                st.code(openapi_yaml, language="yaml")
            else:
                st.code(openapi_json, language="json")

        with tab_mermaid:
            st.download_button(
                f"⬇️ {t('doc_download')} architecture.md",
                data=arch_text,
                file_name="architecture.md",
                mime="text/markdown",
            )
            render_mermaid_from_markdown(arch_text)
            with st.expander("Code source architecture.md" if lang == "fr" else "Raw architecture.md"):
                st.code(arch_text, language="markdown")
