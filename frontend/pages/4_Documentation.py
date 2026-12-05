"""Page 4 — Résultats & Documentation (Modules, Swagger OpenAPI, README avant/après diff, Mermaid, Exports)."""

from __future__ import annotations

import difflib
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
from frontend.components.exporters import (
    build_combined_markdown,
    export_documentation_html,
    export_documentation_pdf,
)
from frontend.components.i18n import get_lang, t
from frontend.components.ui import (
    render_hero,
    render_mermaid_from_markdown,
    render_swagger_ui,
    setup_page,
)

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
        readme_before = content.get("readme_before", "")
        readme_diff = content.get("readme_diff", "")
        if not readme_diff and (readme_before or readme_text):
            readme_diff = "\n".join(
                difflib.unified_diff(
                    readme_before.splitlines(),
                    readme_text.splitlines(),
                    fromfile="README.md (avant)",
                    tofile="README.md (après)",
                    lineterm="",
                )
            )

        modules_text = content.get("modules", "")
        openapi_yaml = content.get("openapi_yaml", "")
        openapi_json = content.get("openapi_json", "")
        arch_text = content.get("architecture", "")

        proj_name = (
            st.session_state.get("imported_projects", {}).get(project_id, {}).get("project_name")
            or project_id
        )

        # Barre globale d'exports (Markdown, HTML, PDF, OpenAPI)
        st.subheader("Exports complets" if lang == "fr" else "Full Exports")
        ex1, ex2, ex3, ex4 = st.columns(4)
        combined_md = build_combined_markdown(proj_name, readme_text, modules_text, arch_text, openapi_yaml)
        with ex1:
            st.download_button(
                "⬇️ Markdown (.md)",
                data=combined_md.encode("utf-8"),
                file_name=f"{proj_name}_documentation.md",
                mime="text/markdown",
            )
        with ex2:
            html_bytes = export_documentation_html(proj_name, readme_text, modules_text, arch_text, openapi_yaml)
            st.download_button(
                "⬇️ HTML (.html)",
                data=html_bytes,
                file_name=f"{proj_name}_documentation.html",
                mime="text/html",
            )
        with ex3:
            pdf_bytes = export_documentation_pdf(proj_name, readme_text, modules_text, arch_text, openapi_yaml)
            st.download_button(
                "⬇️ PDF (.pdf)",
                data=pdf_bytes,
                file_name=f"{proj_name}_documentation.pdf",
                mime="application/pdf",
            )
        with ex4:
            st.download_button(
                "⬇️ OpenAPI (.yaml)",
                data=openapi_yaml.encode("utf-8"),
                file_name="openapi.yaml",
                mime="application/x-yaml",
            )

        st.divider()

        tab_md, tab_openapi, tab_readme, tab_mermaid = st.tabs(
            [
                "Documentation",
                "OpenAPI (Swagger)",
                "README avant/après + Diff",
                "Architecture Mermaid",
            ]
        )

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
            view_mode = st.radio(
                "Affichage" if lang == "fr" else "View",
                ["Swagger UI", "YAML", "JSON"],
                horizontal=True,
            )
            if view_mode == "Swagger UI":
                render_swagger_ui(openapi_json)
            elif view_mode == "YAML":
                st.code(openapi_yaml, language="yaml")
            else:
                st.code(openapi_json, language="json")

        with tab_readme:
            st.download_button(
                f"⬇️ {t('doc_download')} README.md",
                data=readme_text,
                file_name="README.md",
                mime="text/markdown",
            )
            col_before, col_after = st.columns(2)
            with col_before:
                st.markdown("#### README avant" if lang == "fr" else "#### README before")
                if readme_before:
                    st.code(readme_before, language="markdown")
                else:
                    st.info("Aucun README.md existant avant analyse." if lang == "fr" else "No existing README.md before analysis.")
            with col_after:
                st.markdown("#### README après AutoDoc AI" if lang == "fr" else "#### README after AutoDoc AI")
                st.markdown(readme_text)

            st.markdown("#### Diff unifié (`README.diff`)" if lang == "fr" else "#### Unified Diff (`README.diff`)")
            st.code(readme_diff or "# Aucune différence détectée", language="diff")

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
