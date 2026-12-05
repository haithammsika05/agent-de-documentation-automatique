"""Page 12 — Paramètres de l'application AutoDoc AI."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.backend_bridge import BackendUnavailableError, check_health
from frontend.components.i18n import t
from frontend.components.ui import render_hero, setup_page

setup_page("settings_title", icon="⚙️")
render_hero(t("settings_title"), "Configuration de la connexion au backend FastAPI et préférences d'affichage.")

current_url = st.session_state.get("backend_url", "http://localhost:8000")
new_url = st.text_input("URL du backend FastAPI (BACKEND_URL)", value=current_url)

if st.button("Enregistrer et tester la connexion"):
    st.session_state["backend_url"] = new_url.strip().rstrip("/")
    try:
        health = check_health(st.session_state["backend_url"])
        st.success(f"Connexion réussie : {health.get('app')} v{health.get('version')} ({health.get('status')})")
    except BackendUnavailableError as exc:
        st.warning(str(exc))
    except Exception as exc:
        st.error(f"Erreur : {exc}")
