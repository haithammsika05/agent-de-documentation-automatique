"""Génère les graphiques du rapport à partir des sorties enregistrées dans evaluation/resultats/.

Usage (depuis rapport_latex/) : python scripts/make_figures.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "evaluation" / "resultats"
FIG = ROOT / "figures"
GREY, BLUE = "#9aa0a6", "#1f6fd1"
TASKS = [("function_documentation", "Fonction"), ("class_documentation", "Classe"), ("module_documentation", "Module"),
         ("api_documentation", "API"), ("readme_generation", "README"), ("architecture_explanation", "Architecture")]

plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "font.family": "DejaVu Sans"})


def eval_chart() -> None:
    rep = json.loads((RES / "evaluation_static_vs_base.json").read_text(encoding="utf-8"))
    st, base = rep["modes"]["static"]["metrics"], rep["modes"]["ollama_base"]["metrics"]
    labels = [lab for key, lab in TASKS]
    s = [st[k]["rouge_l"] for k, _ in TASKS]
    b = [base[k]["rouge_l"] for k, _ in TASKS]
    x = range(len(labels))
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    ax.bar([i - 0.2 for i in x], s, 0.38, color=GREY, label="statique (gabarits + analyse)")
    ax.bar([i + 0.2 for i in x], b, 0.38, color=BLUE, label="qwen2.5-coder:7b de base")
    for i, (a, c) in enumerate(zip(s, b)):
        ax.text(i - 0.2, a + 0.02, f"{a:.2f}", ha="center", fontsize=7)
        ax.text(i + 0.2, c + 0.02, f"{c:.2f}", ha="center", fontsize=7)
    ax.set_xticks(list(x), labels)
    ax.set_ylim(0, 1.32)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_ylabel("ROUGE-L")
    ax.legend(frameon=False, loc="upper right", fontsize=7.5, ncol=2)
    ax.set_title(f"ROUGE-L par tâche, {rep['test_examples']} cas de test (1 par tâche), seed {rep['seed']}", fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "eval_static_vs_base.pdf")
    plt.close(fig)


def dataset_chart() -> None:
    stats = json.loads((RES / "dataset_statistics.json").read_text(encoding="utf-8"))
    names = {"functions": "Fonctions", "classes_modules": "Classes et modules", "api": "API", "readme": "README",
             "architecture": "Architecture", "drift": "Écarts"}
    items = sorted(stats["by_category"].items(), key=lambda kv: kv[1]["count"] / kv[1]["target"])
    fig, ax = plt.subplots(figsize=(6.4, 2.3))
    for i, (k, v) in enumerate(items):
        ax.barh(i, v["count"], color=BLUE if k == "api" else GREY, height=0.55)
        ax.plot([v["target"]] * 2, [i - 0.38, i + 0.38], color="black", lw=1.6)
        ax.text(max(v["count"], v["target"]) + 6, i, f"{v['count']} / {v['target']} ({v['count'] / v['target']:.0%})",
                va="center", fontsize=7.5)
    ax.set_yticks(range(len(items)), [names[k] for k, _ in items])
    ax.set_xlim(0, 430)
    ax.set_xlabel("exemples vérifiés (barre) et objectif (trait)")
    ax.set_title(f"{stats['final_verified']} exemples vérifiés pour un objectif de 1 500", fontsize=9, loc="left")
    fig.tight_layout()
    fig.savefig(FIG / "dataset_categories.pdf")
    plt.close(fig)


if __name__ == "__main__":
    FIG.mkdir(exist_ok=True)
    eval_chart()
    dataset_chart()
    print("figures écrites dans", FIG)
