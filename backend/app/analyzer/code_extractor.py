"""Module 2 (suite) — Extraction et consolidation des données AST (Python + JS/TS) d'un projet."""

from pathlib import Path
from typing import Any

from app.analyzer.ast_analyzer import analyze_python_file
from app.analyzer.ts_analyzer import analyze_js_ts_file


def extract_project_code(
    project_path: str | Path,
    python_files: list[str],
    js_ts_files: list[str] | None = None,
) -> dict[str, Any]:
    """Analyse l'ensemble des fichiers sources Python et JS/TS d'un projet et agrège les statistiques."""
    root = Path(project_path).expanduser().resolve()
    modules: list[dict[str, Any]] = []
    total_functions = 0
    total_classes = 0
    total_methods = 0
    total_comments = 0
    all_dependencies: set[str] = set()

    for rel_file in python_files:
        module_info = analyze_python_file(root / rel_file, root_path=root)
        modules.append(module_info)

    for rel_file in js_ts_files or []:
        module_info = analyze_js_ts_file(root / rel_file, root_path=root)
        modules.append(module_info)

    for module_info in modules:
        total_functions += len(module_info.get("functions", []))
        classes = module_info.get("classes", [])
        total_classes += len(classes)
        total_methods += sum(len(cls.get("methods", [])) for cls in classes)
        total_comments += len(module_info.get("comments", []))
        all_dependencies.update(module_info.get("dependencies", []))

    return {
        "project_name": root.name,
        "modules_analyzed": len(modules),
        "total_functions": total_functions,
        "total_classes": total_classes,
        "total_methods": total_methods,
        "total_comments": total_comments,
        "dependencies": sorted(all_dependencies),
        "modules": modules,
    }
