"""Composants graphiques, thème clair/sombre, Swagger UI et rendu Mermaid pour AutoDoc AI."""

from __future__ import annotations

import html
import json
import os
import re

os.environ.setdefault("MPLBACKEND", "Agg")

import streamlit as st
import streamlit.components.v1 as components

from frontend.components.i18n import get_lang, t
from frontend.components.state import init_session_state

LIGHT_CSS = """
<style>
.stApp { background-color: #f8fafc; color: #0f172a; }
[data-testid="stSidebar"] { background-color: #ffffff; border-right: 1px solid #e2e8f0; }
.autodoc-hero {
    background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 60%, #0284c7 100%);
    color: #ffffff;
    padding: 1.4rem 1.8rem;
    border-radius: 14px;
    margin-bottom: 1.25rem;
    box-shadow: 0 10px 25px rgba(15, 23, 42, 0.14);
}
.autodoc-hero h1 { margin: 0 0 0.35rem 0; font-size: 1.75rem; font-weight: 700; color: #ffffff; }
.autodoc-hero p { margin: 0; opacity: 0.92; font-size: 1rem; color: #e2e8f0; }
.autodoc-card {
    background: #ffffff;
    color: #0f172a;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 1rem 1.2rem;
    margin-bottom: 0.9rem;
    box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
}
.badge { display: inline-block; padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
.badge-coherent { background: #dcfce7; color: #166534; }
.badge-missing  { background: #fef3c7; color: #92400e; }
.badge-obsolete { background: #ffedd5; color: #9a3412; }
.badge-incorrect { background: #fee2e2; color: #991b1b; }
</style>
"""

DARK_CSS = """
<style>
.stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
    background-color: #0b1120 !important;
    color: #e2e8f0 !important;
}
[data-testid="stSidebar"] {
    background-color: #111827 !important;
    border-right: 1px solid #1e293b;
    color: #e2e8f0 !important;
}
.stMarkdown, .stText, p, li, label, h1, h2, h3, h4, span { color: #e2e8f0; }
.autodoc-hero {
    background: linear-gradient(135deg, #020617 0%, #1e3a8a 55%, #0369a1 100%);
    color: #f8fafc;
    padding: 1.4rem 1.8rem;
    border-radius: 14px;
    margin-bottom: 1.25rem;
    border: 1px solid #1e40af;
    box-shadow: 0 10px 25px rgba(0, 0, 0, 0.45);
}
.autodoc-hero h1 { margin: 0 0 0.35rem 0; font-size: 1.75rem; font-weight: 700; color: #ffffff; }
.autodoc-hero p { margin: 0; opacity: 0.92; font-size: 1rem; color: #cbd5e1; }
.autodoc-card {
    background: #1e293b;
    color: #f1f5f9;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 1rem 1.2rem;
    margin-bottom: 0.9rem;
}
.badge { display: inline-block; padding: 0.2rem 0.6rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
.badge-coherent { background: #14532d; color: #bbf7d0; }
.badge-missing  { background: #78350f; color: #fde68a; }
.badge-obsolete { background: #7c2d12; color: #fed7aa; }
.badge-incorrect { background: #7f1d1d; color: #fecaca; }
</style>
"""


def setup_page(title_key: str, icon: str = "📘") -> None:
    """Configure la page Streamlit, le thème clair/sombre et la barre latérale commune."""
    init_session_state()
    st.set_page_config(
        page_title=f"{t(title_key)} | AutoDoc AI",
        page_icon=icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )

    with st.sidebar:
        st.markdown(f"### {icon} AutoDoc AI")
        st.caption(t("app_subtitle"))

        col_l, col_t = st.columns(2)
        with col_l:
            selected_lang = st.selectbox(
                t("sidebar_lang"),
                options=["fr", "en"],
                index=0 if st.session_state["lang"] == "fr" else 1,
                format_func=lambda code: "FR" if code == "fr" else "EN",
            )
            if selected_lang != st.session_state["lang"]:
                st.session_state["lang"] = selected_lang
                st.rerun()

        with col_t:
            lang = get_lang()
            selected_theme = st.selectbox(
                t("sidebar_theme"),
                options=["light", "dark"],
                index=0 if st.session_state.get("theme", "light") == "light" else 1,
                format_func=lambda th: ("☀️ Clair" if th == "light" else "🌙 Sombre")
                if lang == "fr"
                else ("☀️ Light" if th == "light" else "🌙 Dark"),
            )
            if selected_theme != st.session_state.get("theme", "light"):
                st.session_state["theme"] = selected_theme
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

    theme = st.session_state.get("theme", "light")
    st.markdown(DARK_CSS if theme == "dark" else LIGHT_CSS, unsafe_allow_html=True)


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


def render_mermaid_from_markdown(markdown_text: str, height: int = 460) -> None:
    """Extrait le bloc ```mermaid d'un document Markdown et l'affiche interactivement."""
    match = re.search(r"```mermaid\s*\n(.*?)```", markdown_text, flags=re.DOTALL)
    if not match:
        st.markdown(markdown_text)
        return

    mermaid_code = match.group(1).strip()
    escaped_code = html.escape(mermaid_code)
    is_dark = st.session_state.get("theme", "light") == "dark"
    bg = "#0f172a" if is_dark else "#ffffff"
    mermaid_theme = "dark" if is_dark else "default"

    html_snippet = f"""
    <html>
      <body style="margin:0;padding:12px;background:{bg};font-family:sans-serif;">
        <div class="mermaid">{escaped_code}</div>
        <script type="module">
          import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
          mermaid.initialize({{ startOnLoad: true, theme: '{mermaid_theme}' }});
        </script>
      </body>
    </html>
    """
    components.html(html_snippet, height=height, scrolling=True)


def render_swagger_ui(openapi_json_text: str, height: int = 580) -> None:
    """Affiche une interface interactive type Swagger UI + explorateur natif hors-ligne."""
    try:
        spec = json.loads(openapi_json_text)
    except Exception:
        st.code(openapi_json_text, language="json")
        return

    paths = spec.get("paths", {})
    if paths:
        method_colors = {
            "get": "#0284c7",
            "post": "#16a34a",
            "put": "#d97706",
            "patch": "#9333ea",
            "delete": "#dc2626",
        }
        for path_str, ops in paths.items():
            if not isinstance(ops, dict):
                continue
            for method_str, op in ops.items():
                if not isinstance(op, dict):
                    continue
                badge_bg = method_colors.get(method_str.lower(), "#475569")
                summary = op.get("summary", "")
                with st.expander(f"{method_str.upper()}  {path_str} — {summary}"):
                    st.markdown(
                        f"<span style='background:{badge_bg};color:#fff;padding:2px 8px;border-radius:4px;font-weight:700;'>"
                        f"{method_str.upper()}</span> <code>{html.escape(path_str)}</code>",
                        unsafe_allow_html=True,
                    )
                    if op.get("description"):
                        st.write(op["description"])
                    if op.get("parameters"):
                        st.markdown("**Paramètres :**")
                        st.json(op["parameters"])
                    if op.get("requestBody"):
                        st.markdown("**Request Body :**")
                        st.json(op["requestBody"])
                    if op.get("responses"):
                        st.markdown("**Réponses :**")
                        st.json(op["responses"])

    spec_literal = json.dumps(spec)
    swagger_html = f"""
    <!DOCTYPE html>
    <html>
      <head>
        <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css" />
        <style>body {{ margin: 0; background: #ffffff; }}</style>
      </head>
      <body>
        <div id="swagger-ui"></div>
        <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
        <script>
          window.addEventListener('load', () => {{
            if (window.SwaggerUIBundle) {{
              window.SwaggerUIBundle({{
                spec: {spec_literal},
                dom_id: '#swagger-ui',
                presets: [window.SwaggerUIBundle.presets.apis],
                layout: 'BaseLayout'
              }});
            }}
          }});
        </script>
      </body>
    </html>
    """
    components.html(swagger_html, height=height, scrolling=True)
