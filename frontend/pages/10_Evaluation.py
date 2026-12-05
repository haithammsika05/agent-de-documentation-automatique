"""Page 10 — Évaluation comparative (Base vs Affiné : OpenAPI, ROUGE-L, BERTScore, Fidélité, F1 écarts)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import streamlit as st

from frontend.components.i18n import get_lang, t
from frontend.components.ui import render_hero, setup_page

setup_page("eval_title", icon="📈")
render_hero(t("eval_title"), "Comparaison modèle de base vs modèle affiné sur D5_test et rapport Markdown.")

lang = get_lang()
RESULTS_DIR = ROOT_DIR / "evaluation" / "results"
REPORT_FILE = ROOT_DIR / "evaluation" / "reports" / "final_report.md"

if st.button("🔄 Relancer la suite d'évaluation (hors BERTScore)" if lang == "fr" else "🔄 Re-run evaluation suite"):
    with st.spinner("Exécution des évaluations en cours..." if lang == "fr" else "Running evaluations..."):
        try:
            from evaluation.run_all import run_all

            run_all(skip_bertscore=True)
            st.success("Évaluation mise à jour !" if lang == "fr" else "Evaluation updated!")
            st.rerun()
        except Exception as exc:
            st.error(f"Erreur d'évaluation : {exc}")

if not RESULTS_DIR.exists():
    st.info("Aucun résultat d'évaluation trouvé dans `evaluation/results/`.")
    st.stop()

# Tableau de synthèse comparatif
summary_rows: list[dict[str, str]] = []
files_map = {
    "Validité OpenAPI 3": RESULTS_DIR / "openapi_results.json",
    "Fidélité au code": RESULTS_DIR / "faithfulness_results.json",
    "ROUGE-L": RESULTS_DIR / "rouge_results.json",
    "BERTScore": RESULTS_DIR / "bertscore_results.json",
}
for axis, jf in files_map.items():
    if not jf.is_file():
        continue
    data = json.loads(jf.read_text(encoding="utf-8"))
    for cfg_name, cfg in data.get("configurations", {}).items():
        avail = bool(cfg.get("available"))
        score = "—"
        if avail:
            if "validity_pct" in cfg:
                score = f"{cfg['validity_pct']:.2f} %"
            elif "hallucination_free_pct" in cfg:
                score = f"{cfg['hallucination_free_pct']:.2f} % (score {cfg.get('avg_grounding_score', 0.0):.4f})"
            elif "metrics" in cfg:
                score = f"F1 {cfg['metrics'].get('f1', 0.0):.4f}"
            elif "f1" in cfg:
                score = f"F1 {cfg['f1']:.4f}"
        summary_rows.append(
            {"Axe": axis, "Configuration": cfg_name, "Disponible": "Oui" if avail else "Non", "Score": score}
        )

disc_file = RESULTS_DIR / "discrepancy_results.json"
if disc_file.is_file():
    disc_data = json.loads(disc_file.read_text(encoding="utf-8"))
    macro_f1 = disc_data.get("metrics", {}).get("macro_avg", {}).get("f1", 0.0)
    summary_rows.append(
        {"Axe": "Détection d'écarts (F1)", "Configuration": "diff_detector (AST)", "Disponible": "Oui", "Score": f"Macro F1 {macro_f1:.4f}"}
    )

if summary_rows:
    st.subheader("Tableau comparatif")
    st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)

if REPORT_FILE.is_file():
    with st.expander("📑 Rapport complet (`evaluation/reports/final_report.md`)", expanded=False):
        st.markdown(REPORT_FILE.read_text(encoding="utf-8"))

png_files = sorted(RESULTS_DIR.glob("*.png"))
if png_files:
    st.subheader("Graphiques comparatifs")
    cols = st.columns(2)
    for idx, pf in enumerate(png_files):
        cols[idx % 2].image(str(pf), caption=pf.name, width="stretch")

json_files = sorted(RESULTS_DIR.glob("*.json"))
if json_files:
    st.subheader("Détails chiffrés (JSON)")
    for jf in json_files:
        with st.expander(f"📄 {jf.name}", expanded=False):
            try:
                st.json(json.loads(jf.read_text(encoding="utf-8")))
            except Exception as exc:
                st.error(f"Erreur de lecture {jf.name} : {exc}")
