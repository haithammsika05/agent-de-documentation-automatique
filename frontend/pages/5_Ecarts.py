"""Page 5 — Détection des écarts code / documentation avec filtres par catégorie."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import streamlit as st

from frontend.components.backend_bridge import (
    BackendUnavailableError,
    get_project_discrepancies,
)
from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

setup_page("diff_title", icon="🔍")
render_hero(t("diff_title"), t("app_subtitle"))

lang = get_lang()
backend_url = st.session_state["backend_url"]
project_id = st.session_state.get("current_project_id")

if not project_id:
    st.info(t("no_analysis_yet"))
else:
    cache = st.session_state.get("discrepancies_cache", {})
    if project_id not in cache:
        if st.button("🔄 Charger les écarts depuis le backend" if lang == "fr" else "🔄 Load discrepancies"):
            try:
                resp = get_project_discrepancies(backend_url, project_id)
                cache[project_id] = resp.get("discrepancies", [])
                st.rerun()
            except BackendUnavailableError as exc:
                st.warning(str(exc))
            except Exception as exc:
                st.error(f"Erreur : {exc}")
        else:
            st.info(t("no_analysis_yet"))
    else:
        raw_items = cache[project_id]
        if not raw_items:
            st.success(
                "Aucun écart détecté pour ce projet !"
                if lang == "fr"
                else "No discrepancies detected for this project!"
            )
        else:
            normalized = []
            for item in raw_items:
                dtype = str(item.get("type", "unknown"))
                status_val = item.get("status") or ("ok" if dtype == "coherent" else "open")
                normalized.append(
                    {
                        "id": item.get("id", ""),
                        "type": dtype,
                        "file": item.get("file", ""),
                        "element": item.get("element", ""),
                        "line": item.get("line", ""),
                        "description": item.get("description", ""),
                        "code_evidence": item.get("code_evidence", ""),
                        "status": status_val,
                    }
                )

            df = pd.DataFrame(normalized)
            col_f1, col_f2, col_f3 = st.columns(3)
            with col_f1:
                types_avail = sorted(df["type"].unique().tolist())
                sel_types = st.multiselect(t("diff_filter_type"), options=types_avail, default=types_avail)
            with col_f2:
                files_avail = sorted(df["file"].unique().tolist())
                sel_files = st.multiselect(t("diff_filter_file"), options=files_avail, default=files_avail)
            with col_f3:
                statuses_avail = sorted(df["status"].unique().tolist())
                sel_statuses = st.multiselect(t("diff_filter_status"), options=statuses_avail, default=statuses_avail)

            filtered = df[
                df["type"].isin(sel_types)
                & df["file"].isin(sel_files)
                & df["status"].isin(sel_statuses)
            ]

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Total écarts" if lang == "fr" else "Total", len(df))
            c2.metric("Affichés" if lang == "fr" else "Filtered", len(filtered))
            c3.metric("Missing", int((df["type"] == "missing").sum()))
            c4.metric("Obsolete / Incorrect", int(df["type"].isin(["obsolete", "incorrect"]).sum()))

            st.dataframe(
                filtered[["id", "type", "file", "element", "line", "description", "status"]],
                use_container_width=True,
                hide_index=True,
            )

            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.download_button(
                    "⬇️ Export JSON",
                    data=json.dumps(filtered.to_dict(orient="records"), indent=2, ensure_ascii=False),
                    file_name=f"discrepancies_{project_id}.json",
                    mime="application/json",
                )
            with col_d2:
                st.download_button(
                    "⬇️ Export CSV",
                    data=filtered.to_csv(index=False).encode("utf-8"),
                    file_name=f"discrepancies_{project_id}.csv",
                    mime="text/csv",
                )
