"""Module 2 (suite) — Extraction et consolidation des données AST d'un projet."""

from pathlib import Path
from typing import Any

from app.analyzer.ast_analyzer import analyze_python_file


def extract_project_code(project_path: str | Path, python_files: list[str]) -> dict[str, Any]:
    """Analyse l'ensemble des fichiers Python d'un projet et agrège les statistiques."""
    root = Path(project_path).expanduser().resolve()
    modules: list[dict[str, Any]] = []
    total_functions = 0
    total_classes = 0
    total_methods = 0
    all_dependencies: set[str] = set()

    for rel_file in python_files:
        file_path = root / rel_file
        module_info = analyze_python_file(file_path, root_path=root)
        modules.append(module_info)

        total_functions += len(module_info.get("functions", []))
        classes = module_info.get("classes", [])
        total_classes += len(classes)
        total_methods += sum(len(cls.get("methods", [])) for cls in classes)
        all_dependencies.update(module_info.get("dependencies", []))

    return {
        "project_name": root.name,
        "modules_analyzed": len(modules),
        "total_functions": total_functions,
        "total_classes": total_classes,
        "total_methods": total_methods,
        "dependencies": sorted(all_dependencies),
        "modules": modules,
    }
