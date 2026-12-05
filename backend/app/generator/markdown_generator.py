"""Module 4.1 — Générateur de documentation technique Markdown par module."""

from typing import Any

from app.generator.llm_agent import LLMAgent


def generate_modules_markdown(
    extracted_code: dict[str, Any],
    agent: LLMAgent | None = None,
) -> str:
    """Génère la documentation Markdown détaillée de tous les modules analysés."""
    llm = agent or LLMAgent()
    project_name = extracted_code.get("project_name", "Projet")
    lines: list[str] = [
        f"# Documentation des modules — {project_name}",
        "",
        f"- **Modules analysés :** {extracted_code.get('modules_analyzed', 0)}",
        f"- **Fonctions :** {extracted_code.get('total_functions', 0)}",
        f"- **Classes :** {extracted_code.get('total_classes', 0)}",
        f"- **Méthodes :** {extracted_code.get('total_methods', 0)}",
        "",
    ]

    for mod in extracted_code.get("modules", []):
        file_path = mod.get("file_path", "unknown")
        lang_tag = mod.get("language", "Python")
        desc = llm.describe_module(mod)
        cit_str = f" — Sources : {', '.join(f'`{c}`' for c in desc.citations)}" if desc.citations else ""
        lines.extend([f"## Module `{file_path}` ({lang_tag})", "", f"{desc.summary}{cit_str}", ""])

        imports = mod.get("imports", [])
        if imports:
            lines.append(f"**Imports :** {', '.join(f'`{i}`' for i in imports)}")
            lines.append("")

        comments = mod.get("comments", [])
        if comments:
            lines.append("**Commentaires clés extraits :**")
            for cm in comments[:5]:
                lines.append(f"- Ligne {cm['line']} : {cm['text']}")
            lines.append("")

        for cls in mod.get("classes", []):
            bases = f"({', '.join(cls['bases'])})" if cls.get("bases") else ""
            lines.append(f"### Classe `{cls['name']}{bases}` (lignes {cls['start_line']}–{cls['end_line']})")
            lines.append("")
            lines.append(cls.get("docstring") or "_Aucune docstring._")
            lines.append("")
            if cls.get("attributes"):
                lines.append(f"- **Attributs détectés :** {', '.join(f'`{a}`' for a in cls['attributes'])}")
            for method in cls.get("methods", []):
                ret = method.get("return_type") or "None/Inconnu"
                lines.append(f"- **`{method['signature']}`** (ligne {method['start_line']}, retour : `{ret}`)")
                if method.get("docstring"):
                    lines.append(f"  - {method['docstring']}")
            lines.append("")

        for func in mod.get("functions", []):
            ret = func.get("return_type") or "None/Inconnu"
            lines.append(f"### Fonction `{func['signature']}` (lignes {func['start_line']}–{func['end_line']})")
            lines.append("")
            lines.append(func.get("docstring") or "_Aucune docstring._")
            lines.append(f"- **Type de retour :** `{ret}`")
            lines.append("")

    return "\n".join(lines).strip() + "\n"
