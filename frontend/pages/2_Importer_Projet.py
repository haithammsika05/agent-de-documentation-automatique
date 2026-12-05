"""Page 2 — Importation du projet (ZIP sécurisé, URL GitHub, dossier local)."""

from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st

from frontend.components.backend_bridge import (
    BackendUnavailableError,
    import_github,
    import_local,
    import_zip,
)
from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

MAX_ZIP_BYTES = 50 * 1024 * 1024
GITHUB_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?$")

setup_page("import_title", icon="📥")
render_hero(t("import_title"), t("import_desc"))

lang = get_lang()
backend_url = st.session_state["backend_url"]


def _validate_zip_bytes(filename: str, raw_bytes: bytes) -> tuple[bool, str, int]:
    """Valide une archive ZIP côté client sans jamais l'extraire ni exécuter de code."""
    if not filename.lower().endswith(".zip"):
        return False, "Seules les archives `.zip` sont acceptées." if lang == "fr" else "Only `.zip` archives are accepted.", 0
    if len(raw_bytes) == 0:
        return False, "L'archive ZIP est vide." if lang == "fr" else "The ZIP archive is empty.", 0
    if len(raw_bytes) > MAX_ZIP_BYTES:
        return False, "Archive ZIP trop volumineuse (> 50 Mo)." if lang == "fr" else "ZIP archive exceeds 50 MB limit.", 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            names = zf.namelist()
            for member in names:
                normalized = member.replace("\\", "/")
                if normalized.startswith("/") or ".." in Path(normalized).parts:
                    msg = f"Chemin dangereux détecté dans le ZIP (Zip Slip) : {member}" if lang == "fr" else f"Unsafe path detected in ZIP: {member}"
                    return False, msg, 0
            return True, "", len(names)
    except zipfile.BadZipFile:
        return False, "Fichier ZIP corrompu ou invalide." if lang == "fr" else "Corrupted or invalid ZIP file.", 0


def _register_imported(record: dict) -> None:
    pid = str(record.get("project_id", ""))
    if pid:
        st.session_state["imported_projects"][pid] = record
        st.session_state["current_project_id"] = pid
        st.success(
            f"Projet importé : `{record.get('project_name')}` (ID : `{pid}`, source : `{record.get('source_type')}`)"
        )


tab_zip, tab_git, tab_local = st.tabs([t("import_tab_zip"), t("import_tab_github"), t("import_tab_local")])

with tab_zip:
    uploaded = st.file_uploader(
        "Sélectionnez une archive `.zip` (<= 50 Mo)" if lang == "fr" else "Select a `.zip` archive (<= 50 MB)",
        type=["zip"],
    )
    if uploaded is not None:
        raw = uploaded.getvalue()
        ok, err_msg, file_count = _validate_zip_bytes(uploaded.name, raw)
        if not ok:
            st.error(err_msg)
        else:
            st.info(
                f"Archive valide : `{uploaded.name}` ({len(raw) / 1024:.1f} Ko, {file_count} entrées)."
                if lang == "fr"
                else f"Valid archive: `{uploaded.name}` ({len(raw) / 1024:.1f} KB, {file_count} entries)."
            )
            if st.button(t("import_btn"), key="btn_import_zip", type="primary"):
                try:
                    res = import_zip(backend_url, uploaded.name, raw)
                    _register_imported(res)
                except BackendUnavailableError as exc:
                    st.warning(str(exc))
                except Exception as exc:
                    st.error(f"Erreur d'importation : {exc}")

with tab_git:
    gh_url = st.text_input(
        "URL du dépôt GitHub public" if lang == "fr" else "Public GitHub repository URL",
        placeholder="https://github.com/pallets/flask",
    ).strip()
    if st.button(t("import_btn"), key="btn_import_github", type="primary"):
        if not GITHUB_URL_RE.match(gh_url):
            st.error(
                "URL GitHub invalide. Format attendu : https://github.com/utilisateur/depot"
                if lang == "fr"
                else "Invalid GitHub URL. Expected format: https://github.com/owner/repo"
            )
        else:
            try:
                with st.spinner("Clonage côté backend..." if lang == "fr" else "Cloning on backend..."):
                    res = import_github(backend_url, gh_url)
                _register_imported(res)
            except BackendUnavailableError as exc:
                st.warning(str(exc))
            except Exception as exc:
                st.error(f"Erreur d'importation GitHub : {exc}")

with tab_local:
    sample_path = ROOT_DIR / "backend" / "examples" / "sample_python_project"
    default_local = str(sample_path) if sample_path.is_dir() else ""
    local_path = st.text_input(
        "Chemin du dossier local accessible par le backend" if lang == "fr" else "Local project folder path accessible by backend",
        value=default_local,
    ).strip()

    if st.button(t("import_btn"), key="btn_import_local", type="primary"):
        if not local_path:
            st.error("Veuillez saisir un chemin de dossier." if lang == "fr" else "Please enter a folder path.")
        else:
            candidate = Path(local_path)
            target_path = str(candidate.resolve()) if candidate.exists() and candidate.is_dir() else local_path
            if not candidate.exists():
                st.info(
                    "Chemin non visible côté frontend : transmission directe au backend (utile sous Docker)."
                    if lang == "fr"
                    else "Path not locally visible on frontend: forwarding directly to backend."
                )
            try:
                res = import_local(backend_url, target_path)
                _register_imported(res)
            except BackendUnavailableError as exc:
                st.warning(str(exc))
            except Exception as exc:
                st.error(f"Erreur d'importation locale : {exc}")

imported = st.session_state.get("imported_projects", {})
if imported:
    st.divider()
    st.subheader("Projets importés dans cette session" if lang == "fr" else "Imported projects in this session")
    st.dataframe(list(imported.values()), width="stretch")
