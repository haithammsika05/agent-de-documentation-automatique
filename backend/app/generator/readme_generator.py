"""Module 4.2 — Générateur automatique de README.md basé sur l'analyse réelle."""

from typing import Any


def generate_readme(
    scan_result: dict[str, Any],
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any],
) -> str:
    """Génère un README.md structuré sans inventer de fonctionnalités absentes."""
    project_name = scan_result.get("project_name", "Projet Python")
    languages = ", ".join(scan_result.get("languages_detected", [])) or "Python"
    deps = ", ".join(f"`{d}`" for d in extracted_code.get("dependencies", [])) or "_Aucune dépendance détectée_"
    tree_str = "\n".join(scan_result.get("tree", []))

    lines: list[str] = [
        f"# {project_name}",
        "",
        "## Présentation",
        f"Documentation générée automatiquement par **AutoDoc AI** à partir de l'analyse statique du code source.",
        "",
        "## Statistiques du projet",
        f"- **Langages détectés :** {languages}",
        f"- **Fichiers analysés :** {scan_result.get('total_files', 0)} (dont {scan_result.get('python_files_count', 0)} Python)",
        f"- **Fonctions :** {extracted_code.get('total_functions', 0)}",
        f"- **Classes :** {extracted_code.get('total_classes', 0)}",
        f"- **Endpoints API :** {endpoints_result.get('total_endpoints', 0)}",
        "",
        "## Technologies et dépendances identifiées",
        deps,
        "",
        "## Structure des dossiers",
        "```text",
        tree_str,
        "```",
        "",
        "## Endpoints API détectés",
    ]

    endpoints = endpoints_result.get("endpoints", [])
    if not endpoints:
        lines.append("_Aucun endpoint API détecté dans le code source._")
    else:
        lines.append("| Méthode | Chemin | Fonction | Fichier |")
        lines.append("| --- | --- | --- | --- |")
        for ep in endpoints:
            lines.append(f"| `{ep['method']}` | `{ep['path']}` | `{ep['function_name']}` | `{ep['file_path']}` |")

    lines.append("")
    return "\n".join(lines)
