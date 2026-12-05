"""Orchestrateur global d'évaluation AutoDoc AI et génération du rapport comparatif final."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evaluation.evaluate_bertscore import run_bertscore_evaluation
from evaluation.evaluate_coverage import run_coverage_evaluation
from evaluation.evaluate_discrepancies import run_discrepancy_evaluation
from evaluation.evaluate_faithfulness import run_faithfulness_evaluation
from evaluation.evaluate_openapi import run_openapi_evaluation
from evaluation.evaluate_rouge import run_rouge_evaluation

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORTS_DIR = PROJECT_ROOT / "evaluation" / "reports"


def generate_final_report(
    rouge_res: dict[str, Any],
    bert_res: dict[str, Any],
    openapi_res: dict[str, Any],
    faith_res: dict[str, Any],
    disc_res: dict[str, Any],
    cov_res: dict[str, Any],
) -> Path:
    """Rédige `evaluation/reports/final_report.md` uniquement à partir des scores réels observés."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / "final_report.md"

    lines: list[str] = [
        "# Rapport d'Évaluation Comparatif — AutoDoc AI",
        "",
        f"**Date d'exécution :** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}  ",
        "**Jeu de test utilisé :** `dataset/D5_test/test.jsonl` (et projets D2 `test` + `sample_python_project`)  ",
        "**Politique d'intégrité :** Tous les scores proviennent d'exécutions réelles (aucun score fictif). "
        "Les configurations LLM (modèle de base vs modèle affiné) apparaissent comme indisponibles si le serveur Ollama ou le modèle GGUF n'est pas encore déployé.",
        "",
        "---",
        "",
        "## Synthèse comparative (Base vs Affiné vs AST déterministe)",
        "",
        "| Axe d'évaluation | Configuration | Disponible | Score principal |",
        "| --- | --- | --- | --- |",
    ]

    for cfg_name, cfg in openapi_res.get("configurations", {}).items():
        val = f"{cfg['validity_pct']:.2f} %" if cfg.get("available") else "—"
        lines.append(f"| Validité OpenAPI 3 | `{cfg_name}` | {'Oui' if cfg.get('available') else 'Non'} | {val} |")

    for cfg_name, cfg in rouge_res.get("configurations", {}).items():
        val = f"F1 {cfg['metrics']['f1']:.4f}" if cfg.get("available") else "—"
        lines.append(f"| ROUGE-L | `{cfg_name}` | {'Oui' if cfg.get('available') else 'Non'} | {val} |")

    for cfg_name, cfg in bert_res.get("configurations", {}).items():
        val = f"F1 {cfg['f1']:.4f}" if cfg.get("available") else "—"
        lines.append(f"| BERTScore | `{cfg_name}` | {'Oui' if cfg.get('available') else 'Non'} | {val} |")

    for cfg_name, cfg in faith_res.get("configurations", {}).items():
        val = f"{cfg['hallucination_free_pct']:.2f} % (score {cfg['avg_grounding_score']:.4f})" if cfg.get("available") else "—"
        lines.append(f"| Fidélité au code | `{cfg_name}` | {'Oui' if cfg.get('available') else 'Non'} | {val} |")

    disc_m = disc_res.get("metrics", {})
    macro = disc_m.get("macro_avg", {})
    lines.append(f"| F1 Détection d'écarts | `diff_detector (AST)` | Oui | Macro F1 {macro.get('f1', 0.0):.4f} |")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 1. Validité OpenAPI 3 (`D5_test` — `api_documentation`)",
            "",
            f"- **Exemples évalués :** `{openapi_res.get('num_samples', 0)}`",
            "",
            "| Configuration | Disponible | Valides | Taux de validité (%) | Détail / Raison |",
            "| --- | --- | ---: | ---: | --- |",
        ]
    )
    for cfg_name, cfg in openapi_res.get("configurations", {}).items():
        if cfg.get("available"):
            lines.append(
                f"| `{cfg_name}` | Oui | {cfg['valid_count']}/{cfg['count']} | {cfg['validity_pct']:.2f} % | — |"
            )
        else:
            lines.append(f"| `{cfg_name}` | Non | — | — | {cfg.get('reason', '')} |")

    lines.extend(
        [
            "",
            "Graphique : `evaluation/results/openapi_comparison.png`",
            "",
            "---",
            "",
            "## 2. Fidélité au code source (anti-hallucination)",
            "",
            "| Configuration | Disponible | Sans hallucination (%) | Score grounding moyen |",
            "| --- | --- | ---: | ---: |",
        ]
    )
    for cfg_name, cfg in faith_res.get("configurations", {}).items():
        if cfg.get("available"):
            lines.append(
                f"| `{cfg_name}` | Oui | {cfg['hallucination_free_pct']:.2f} % | {cfg['avg_grounding_score']:.4f} |"
            )
        else:
            lines.append(f"| `{cfg_name}` | Non | — | — |")

    lines.extend(
        [
            "",
            "Graphique : `evaluation/results/faithfulness_comparison.png`",
            "",
            "---",
            "",
            "## 3. Évaluation ROUGE-L (`D5_test` — génération de descriptions)",
            "",
            f"- **Nombre d'exemples évalués :** `{rouge_res.get('num_samples', 0)}`",
            "",
            "| Configuration | Disponible | Precision | Recall | ROUGE-L F1 |",
            "| --- | --- | ---: | ---: | ---: |",
        ]
    )

    for cfg_name, cfg in rouge_res.get("configurations", {}).items():
        if cfg.get("available"):
            m = cfg["metrics"]
            lines.append(
                f"| `{cfg_name}` | Oui | {m['precision']:.4f} | {m['recall']:.4f} | {m['f1']:.4f} |"
            )
        else:
            lines.append(f"| `{cfg_name}` | Non ({cfg.get('reason', '')}) | — | — | — |")

    lines.extend(
        [
            "",
            "Graphique : `evaluation/results/rouge_comparison.png`",
            "",
            "---",
            "",
            "## 4. Évaluation BERTScore (similarité sémantique)",
            "",
            f"- **Modèle :** `{bert_res.get('model_type', '')}`",
            "",
            "| Configuration | Disponible | Precision | Recall | BERTScore F1 |",
            "| --- | --- | ---: | ---: | ---: |",
        ]
    )

    for cfg_name, cfg in bert_res.get("configurations", {}).items():
        if cfg.get("available"):
            lines.append(
                f"| `{cfg_name}` | Oui | {cfg['precision']:.4f} | {cfg['recall']:.4f} | {cfg['f1']:.4f} |"
            )
        else:
            lines.append(f"| `{cfg_name}` | Non ({cfg.get('reason', '')}) | — | — | — |")

    weighted = disc_m.get("weighted_avg", {})
    lines.extend(
        [
            "",
            "Graphique : `evaluation/results/bertscore_comparison.png`",
            "",
            "---",
            "",
            "## 5. Détection des écarts (`Precision`, `Recall`, `F1-score`)",
            "",
            f"- **Dataset :** `{disc_res.get('dataset')}` (`{disc_res.get('num_samples', 0)}` exemples)",
            f"- **Accuracy globale :** `{disc_m.get('accuracy', 0.0):.4f}`",
            f"- **Macro avg F1 :** `{macro.get('f1', 0.0):.4f}` (Precision `{macro.get('precision', 0.0):.4f}`, Recall `{macro.get('recall', 0.0):.4f}`)",
            f"- **Weighted avg F1 :** `{weighted.get('f1', 0.0):.4f}`",
            "",
            "| Classe | Precision | Recall | F1-score | Support |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )

    for lbl, cls_m in disc_m.get("per_class", {}).items():
        lines.append(
            f"| `{lbl}` | {cls_m['precision']:.4f} | {cls_m['recall']:.4f} | {cls_m['f1']:.4f} | {cls_m['support']} |"
        )

    lines.extend(
        [
            "",
            f"> **Observation technique :** {disc_res.get('observations', '')}",
            "",
            "Graphique : `evaluation/results/discrepancy_metrics.png`",
            "",
            "---",
            "",
            "## 6. Couverture documentaire",
            "",
            f"- **Projets évalués :** `{cov_res.get('projects_evaluated', 0)}`",
            f"- **Couverture moyenne avant AutoDoc AI (docstrings existantes) :** `{cov_res.get('average_coverage_before_pct', 0.0):.2f} %`",
            f"- **Couverture moyenne après AutoDoc AI (`modules.md` + `openapi`) :** `{cov_res.get('average_coverage_after_pct', 0.0):.2f} %`",
            "",
            "| Projet | Fichiers Python | Éléments documentables | Avant (%) | Après AutoDoc AI (%) |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )

    for p in cov_res.get("projects", []):
        lines.append(
            f"| `{p['project_name']}` | {p['python_files']} | {p['total_documentable_elements']} "
            f"| {p['coverage_before_pct']:.2f} % | {p['coverage_after_pct']:.2f} % |"
        )

    lines.extend(
        [
            "",
            "Graphique : `evaluation/results/coverage_comparison.png`",
            "",
        ]
    )

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def run_all(
    limit_generation: int | None = None,
    skip_bertscore: bool = False,
) -> dict[str, Any]:
    """Exécute toutes les évaluations et génère le rapport final."""
    rouge_res = run_rouge_evaluation(limit=limit_generation)
    if skip_bertscore and (PROJECT_ROOT / "evaluation" / "results" / "bertscore_results.json").is_file():
        bert_res = json.loads((PROJECT_ROOT / "evaluation" / "results" / "bertscore_results.json").read_text(encoding="utf-8"))
    else:
        bert_res = run_bertscore_evaluation(limit=limit_generation)
    openapi_res = run_openapi_evaluation(limit=limit_generation)
    faith_res = run_faithfulness_evaluation(limit=limit_generation)
    disc_res = run_discrepancy_evaluation(use_d5=True)
    cov_res = run_coverage_evaluation()

    rouge_clean = {k: v for k, v in rouge_res.items() if k != "_predictions_cache"}
    report_path = generate_final_report(rouge_clean, bert_res, openapi_res, faith_res, disc_res, cov_res)
    return {
        "rouge": rouge_clean,
        "bertscore": bert_res,
        "openapi": openapi_res,
        "faithfulness": faith_res,
        "discrepancies": disc_res,
        "coverage": cov_res,
        "report_path": str(report_path),
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Exécute la suite d'évaluation AutoDoc AI.")
    parser.add_argument("--limit", type=int, default=None, help="Limite d'exemples sur D5.")
    parser.add_argument("--skip-bertscore", action="store_true", help="Réutilise bertscore_results.json si présent.")
    args = parser.parse_args()
    summary = run_all(limit_generation=args.limit, skip_bertscore=args.skip_bertscore)
    print(json.dumps({"report_path": summary["report_path"]}, indent=2, ensure_ascii=False))
