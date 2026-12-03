"""Composants graphiques, styles CSS et rendu Mermaid pour AutoDoc AI."""

from __future__ import annotations

import html
import re

import streamlit as st
import streamlit.components.v1 as components

from frontend.components.i18n import t
from frontend.components.state import init_session_state

CUSTOM_CSS = """
<style>
.autodoc-hero {
    background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #0284c7 100%);
    color: #ffffff;
    padding: 1.5rem 2rem;
    border-radius: 14px;
    margin-bottom: 1.25rem;
    box-shadow: 0 10px 25px rgba(15, 23, 42, 0.14);
}
.autodoc-hero h1 {
    margin: 0 0 0.35rem 0;
    font-size: 1.8rem;
    font-weight: 700;
}
.autodoc-hero p {
    margin: 0;
    opacity: 0.92;
    font-size: 1rem;
}
.autodoc-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 1rem 1.2rem;
    margin-bottom: 0.9rem;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}
.badge {
    display: inline-block;
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
}
.badge-coherent { background: #dcfce7; color: #166534; }
.badge-missing  { background: #fef3c7; color: #92400e; }
.badge-obsolete { background: #ffedd5; color: #9a3412; }
.badge-incorrect { background: #fee2e2; color: #991b1b; }
</style>
"""


def setup_page(title_key: str, icon: str = "📘") -> None:
    """Configure la page Streamlit, le style et la barre latérale commune."""
    st.set_page_config(
        page_title=f"{t(title_key)} | AutoDoc AI",
        page_icon=icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    init_session_state()
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown(f"### {icon} AutoDoc AI")
        st.caption(t("app_subtitle"))

        selected_lang = st.selectbox(
            t("sidebar_lang"),
            options=["fr", "en"],
            index=0 if st.session_state["lang"] == "fr" else 1,
            format_func=lambda code: "Français (FR)" if code == "fr" else "English (EN)",
        )
        if selected_lang != st.session_state["lang"]:
            st.session_state["lang"] = selected_lang
            st.rerun()

        st.divider()
        backend_url = st.text_input(
            t("sidebar_backend"),
            value=st.session_state["backend_url"],
        ).strip().rstrip("/")
        if backend_url:
            st.session_state["backend_url"] = backend_url

        active_id = st.session_state.get("current_project_id")
        projects = st.session_state.get("imported_projects", {})
        if active_id and active_id in projects:
            proj_name = projects[active_id].get("project_name", active_id)
            st.success(f"{t('sidebar_active_project')} : `{proj_name}` (`{active_id}`)")
        else:
            st.info(t("sidebar_no_project"))

        st.divider()
        st.caption(t("sidebar_authors"))


def render_hero(title: str, subtitle: str) -> None:
    """Affiche une bannière d'en-tête moderne."""
    st.markdown(
        f"""
        <div class="autodoc-hero">
            <h1>{html.escape(title)}</h1>
            <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_mermaid_from_markdown(markdown_text: str, height: int = 440) -> None:
    """Extrait le bloc ```mermaid d'un document Markdown et l'affiche interactivement."""
    match = re.search(r"```mermaid\s*\n(.*?)```", markdown_text, flags=re.DOTALL)
    if not match:
        st.markdown(markdown_text)
        return

    mermaid_code = match.group(1).strip()
    escaped_code = html.escape(mermaid_code)
    html_snippet = f"""
    <html>
      <body style="margin:0;padding:12px;background:#ffffff;font-family:sans-serif;">
        <div class="mermaid">{escaped_code}</div>
        <script type="module">
          import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
          mermaid.initialize({{ startOnLoad: true, theme: 'default' }});
        </script>
      </body>
    </html>
    """
    components.html(html_snippet, height=height, scrolling=True)
