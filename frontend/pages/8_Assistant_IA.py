"""Page 8 — Assistant IA (RAG) connecté au backend FastAPI."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.backend_bridge import BackendUnavailableError, get_client
from frontend.components.ui import render_hero, setup_page

setup_page("Assistant IA (RAG)", icon="🤖")
render_hero("Assistant IA — Questions sur le projet (RAG)", "Posez des questions sur le code source analysé. Les réponses citent uniquement les fichiers et lignes sources.")

project_id = st.session_state.get("current_project_id")
if not project_id:
    st.info("Importez et analysez d'abord un projet dans les pages **Importer un projet** et **Analyse**.")
    st.stop()

st.caption(f"Projet actif : `{project_id}`")

rag_history: dict[str, list[dict]] = st.session_state.setdefault("rag_history", {})
project_messages = rag_history.setdefault(project_id, [])

suggestions = [
    "Explique-moi ce projet",
    "Quelles sont les routes API ?",
    "Où se trouve UserService ?",
    "Quelles sont les dépendances ?",
]
cols = st.columns(len(suggestions))
for idx, q in enumerate(suggestions):
    if cols[idx].button(q, key=f"sugg_{idx}"):
        st.session_state["pending_question"] = q

prompt = st.chat_input("Posez votre question sur le projet analysé...")
if not prompt and st.session_state.get("pending_question"):
    prompt = st.session_state.pop("pending_question")

for msg in project_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("Sources citées"):
                for src in msg["sources"]:
                    st.markdown(f"- **`{src['file_path']}`** (lignes {src['start_line']}–{src['end_line']})")
                    st.code(src.get("excerpt", ""), language="python")

if prompt:
    project_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            client = get_client(st.session_state.get("backend_url"))
            resp = client.ask_question(project_id, prompt)
            answer = resp.get("answer", "Aucune réponse.")
            sources = resp.get("sources", [])
            st.markdown(answer)
            if sources:
                with st.expander("Sources citées"):
                    for src in sources:
                        st.markdown(f"- **`{src['file_path']}`** (lignes {src['start_line']}–{src['end_line']})")
                        st.code(src.get("excerpt", ""), language="python")
            project_messages.append(
                {"role": "assistant", "content": answer, "sources": sources}
            )
        except BackendUnavailableError as exc:
            st.warning(str(exc))
        except Exception as exc:
            st.error(f"Erreur lors de la requête RAG : {exc}")
