"""Module 4.4 — Générateur de documentation d'architecture et diagramme Mermaid."""

from typing import Any


def generate_architecture_doc(
    scan_result: dict[str, Any],
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any],
) -> str:
    """Génère un document d'architecture avec un diagramme Mermaid."""
    project_name = scan_result.get("project_name", "Projet")
    modules = extracted_code.get("modules", [])
    endpoints = endpoints_result.get("endpoints", [])

    mermaid_lines = [
        "```mermaid",
        "flowchart TD",
        f'    PROJ["Projet: {project_name}"]',
    ]

    for idx, mod in enumerate(modules[:15]):
        mod_id = f"M{idx}"
        label = mod.get("file_path", f"module_{idx}")
        mermaid_lines.append(f'    {mod_id}["{label}"]')
        mermaid_lines.append(f"    PROJ --> {mod_id}")

    if endpoints:
        mermaid_lines.append('    API["Endpoints API"]')
        mermaid_lines.append("    PROJ --> API")
        for idx, ep in enumerate(endpoints[:10]):
            ep_id = f"EP{idx}"
            mermaid_lines.append(f'    {ep_id}["{ep["method"]} {ep["path"]}"]')
            mermaid_lines.append(f"    API --> {ep_id}")

    mermaid_lines.append("```")

    lines = [
        f"# Architecture — {project_name}",
        "",
        "## Vue d'ensemble",
        f"- **Modules Python analysés :** {len(modules)}",
        f"- **Endpoints API exposés :** {len(endpoints)}",
        f"- **Dépendances externes/internes :** {', '.join(extracted_code.get('dependencies', [])) or 'Aucune'}",
        "",
        "## Diagramme d'architecture (Mermaid)",
        "",
        *mermaid_lines,
        "",
    ]
    return "\n".join(lines)
