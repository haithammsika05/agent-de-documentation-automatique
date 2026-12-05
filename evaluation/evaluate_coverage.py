"""Évaluation de la couverture documentaire avant et après AutoDoc AI."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analyzer.code_extractor import extract_project_code  # noqa: E402
from app.analyzer.endpoint_detector import detect_project_endpoints  # noqa: E402
from app.analyzer.file_scanner import scan_project  # noqa: E402
from app.generator.markdown_generator import generate_modules_markdown  # noqa: E402
from app.generator.openapi_generator import generate_openapi_spec  # noqa: E402

D2_PATH = PROJECT_ROOT / "dataset" / "D2_projects" / "projects.jsonl"
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"


def evaluate_project_coverage(project_dir: Path, project_name: str) -> dict[str, Any]:
    """Mesure la couverture documentaire avant (docstrings) et après génération AutoDoc AI."""
    scan_res = scan_project(project_dir)
    extracted = extract_project_code(project_dir, scan_res["python_files"])
    endpoints_res = detect_project_endpoints(project_dir, scan_res["python_files"])

    modules_md = generate_modules_markdown(extracted)
    openapi_spec = generate_openapi_spec(project_name, endpoints_res)

    total_elements = 0
    initially_documented = 0
    generated_documented = 0

    for mod in extracted.get("modules", []):
        for func in mod.get("functions", []):
            if func["name"].startswith("_"):
                continue
            total_elements += 1
            if func.get("docstring"):
                initially_documented += 1
            if func["name"] in modules_md:
                generated_documented += 1

        for cls in mod.get("classes", []):
            if cls["name"].startswith("_"):
                continue
            total_elements += 1
            if cls.get("docstring"):
                initially_documented += 1
            if cls["name"] in modules_md:
                generated_documented += 1

    openapi_paths = openapi_spec.get("paths", {})
    for ep in endpoints_res.get("endpoints", []):
        total_elements += 1
        doc = ep.get("docstring")
        if doc and doc != "unknown":
            initially_documented += 1
        path_entry = openapi_paths.get(ep["path"], {})
        if ep["method"].lower() in path_entry:
            generated_documented += 1

    before_pct = round(100.0 * initially_documented / total_elements, 2) if total_elements else 0.0
    after_pct = round(100.0 * generated_documented / total_elements, 2) if total_elements else 0.0

    return {
        "project_name": project_name,
        "python_files": scan_res["python_files_count"],
        "total_documentable_elements": total_elements,
        "documented_before": initially_documented,
        "documented_after_autodoc": generated_documented,
        "coverage_before_pct": before_pct,
        "coverage_after_pct": after_pct,
    }


def run_coverage_evaluation() -> dict[str, Any]:
    """Évalue la couverture documentaire sur les projets réels de D2 (`test`) et le projet exemple."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    project_results: list[dict[str, Any]] = []

    sample_dir = BACKEND_DIR / "examples" / "sample_python_project"
    if sample_dir.is_dir():
        project_results.append(evaluate_project_coverage(sample_dir, "sample_python_project"))

    d2_rows = [json.loads(l) for l in D2_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    for row in d2_rows:
        if row.get("split") != "test" or not row.get("source_files"):
            continue
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            for sf in row["source_files"]:
                if sf.get("language") != "python":
                    continue
                target = tmp_path / sf["file_path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(sf["code"], encoding="utf-8")
            if row.get("readme_original"):
                (tmp_path / "README.md").write_text(row["readme_original"], encoding="utf-8")
            project_results.append(evaluate_project_coverage(tmp_path, row["project_name"]))

    valid = [p for p in project_results if p["total_documentable_elements"] > 0]
    avg_before = round(sum(p["coverage_before_pct"] for p in valid) / len(valid), 2) if valid else 0.0
    avg_after = round(sum(p["coverage_after_pct"] for p in valid) / len(valid), 2) if valid else 0.0

    output = {
        "projects_evaluated": len(valid),
        "average_coverage_before_pct": avg_before,
        "average_coverage_after_pct": avg_after,
        "projects": valid,
    }

    (RESULTS_DIR / "coverage_results.json").write_text(
        json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if valid:
        fig, ax = plt.subplots(figsize=(8, 4))
        names = [p["project_name"] for p in valid]
        x = range(len(names))
        w = 0.35
        ax.bar([i - w / 2 for i in x], [p["coverage_before_pct"] for p in valid], width=w, label="Avant (docstrings)", color="#94a3b8")
        ax.bar([i + w / 2 for i in x], [p["coverage_after_pct"] for p in valid], width=w, label="Après AutoDoc AI", color="#0284c7")
        ax.set_xticks(list(x))
        ax.set_xticklabels(names, rotation=15, ha="right")
        ax.set_ylim(0, 110)
        ax.set_ylabel("Couverture (%)")
        ax.set_title("Couverture documentaire avant / après AutoDoc AI")
        ax.legend()
        plt.tight_layout()
        fig.savefig(RESULTS_DIR / "coverage_comparison.png", dpi=150)
        plt.close(fig)

    return output


if __name__ == "__main__":
    print(json.dumps(run_coverage_evaluation(), indent=2, ensure_ascii=False))
