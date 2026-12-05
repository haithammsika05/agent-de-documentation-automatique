"""Module 4.2 — Générateur et metteur à jour de README.md basé sur l'analyse réelle."""

from __future__ import annotations

import difflib
import re
from typing import TYPE_CHECKING, Any

from app.generator.grounding import build_project_inventory

if TYPE_CHECKING:
    from app.generator.llm_agent import LLMAgent

AUTODOC_START_MARKER = "<!-- AUTODOC:START -->"
AUTODOC_END_MARKER = "<!-- AUTODOC:END -->"


def compute_readme_diff(before_text: str, after_text: str) -> str:
    """Retourne le diff unifié entre l'ancien README et le nouveau."""
    diff_lines = difflib.unified_diff(
        before_text.splitlines(),
        after_text.splitlines(),
        fromfile="README.md (avant)",
        tofile="README.md (après AutoDoc AI)",
        lineterm="",
    )
    return "\n".join(diff_lines)


def _strip_existing_autodoc_sections(existing_readme: str) -> str:
    """Supprime d'éventuelles anciennes sections gérées par AutoDoc pour éviter les doublons."""
    if AUTODOC_START_MARKER in existing_readme and AUTODOC_END_MARKER in existing_readme:
        pattern = re.compile(
            re.escape(AUTODOC_START_MARKER) + r".*?" + re.escape(AUTODOC_END_MARKER),
            flags=re.DOTALL,
        )
        cleaned = pattern.sub("", existing_readme).strip()
        return cleaned

    managed_headers = {
        "## Statistiques du projet",
        "## Technologies et dépendances identifiées",
        "## Structure des dossiers",
        "## Endpoints API détectés",
        "## Endpoints",
        "## Modules documentés",
    }
    kept_lines: list[str] = []
    skipping = False
    for line in existing_readme.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            skipping = stripped in managed_headers
        if not skipping:
            kept_lines.append(line)
    return "\n".join(kept_lines).strip()


def generate_readme(
    scan_result: dict[str, Any],
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any],
    existing_readme: str | None = None,
    agent: "LLMAgent | None" = None,
) -> str:
    """Crée ou met à jour un README.md structuré sans inventer de fonctionnalités absentes."""
    project_name = scan_result.get("project_name", "Projet")
    languages = ", ".join(scan_result.get("languages_detected", [])) or "Python"
    deps = ", ".join(f"`{d}`" for d in extracted_code.get("dependencies", [])) or "_Aucune dépendance détectée_"
    tree_str = "\n".join(scan_result.get("tree", []))
    files_count = scan_result.get("python_files_count", 0) + scan_result.get("js_ts_files_count", 0)

    intro_fallback = (
        "Documentation générée automatiquement par **AutoDoc AI** à partir de l'analyse statique du code source."
    )
    if agent is not None and agent.is_llm_enabled():
        modules_list = [f"`{m['file_path']}` [ligne 1-{max(1, m.get('lines', 1))}]" for m in extracted_code.get("modules", [])[:10]]
        prompt = (
            f"Rédige un court paragraphe de présentation (2 phrases en français) pour le projet `{project_name}` "
            f"uniquement à partir des éléments suivants : langages={languages}, modules={modules_list}, "
            f"endpoints={endpoints_result.get('total_endpoints', 0)}. Cite au moins un fichier [fichier:ligne]."
        )
        inv = build_project_inventory(extracted_code, endpoints_result)
        intro_text, _, _ = agent.generate_grounded_text(prompt, inv, intro_fallback)
    else:
        intro_text = intro_fallback

    managed_lines: list[str] = [
        AUTODOC_START_MARKER,
        "## Statistiques du projet",
        f"- **Langages détectés :** {languages}",
        f"- **Fichiers analysés :** {scan_result.get('total_files', 0)} (dont {files_count} fichiers sources analysés)",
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
        "## Modules documentés",
    ]

    modules = extracted_code.get("modules", [])
    if not modules:
        managed_lines.append("_Aucun module source détecté._")
    else:
        for mod in modules[:25]:
            fpath = mod.get("file_path", "unknown")
            lines_cnt = max(1, int(mod.get("lines") or 1))
            fn_cnt = len(mod.get("functions", []))
            cls_cnt = len(mod.get("classes", []))
            managed_lines.append(
                f"- `{fpath}` (`[{fpath}:1-{lines_cnt}]`) — {cls_cnt} classe(s), {fn_cnt} fonction(s)"
            )

    managed_lines.extend(["", "## Endpoints API détectés"])
    endpoints = endpoints_result.get("endpoints", [])
    if not endpoints:
        managed_lines.append("_Aucun endpoint API détecté dans le code source._")
    else:
        managed_lines.append("| Méthode | Chemin | Fonction | Source |")
        managed_lines.append("| --- | --- | --- | --- |")
        for ep in endpoints:
            managed_lines.append(
                f"| `{ep['method']}` | `{ep['path']}` | `{ep['function_name']}` | `[{ep['file_path']}:{ep['line']}]` |"
            )
    managed_lines.append(AUTODOC_END_MARKER)
    managed_block = "\n".join(managed_lines)

    if existing_readme and existing_readme.strip():
        preserved = _strip_existing_autodoc_sections(existing_readme)
        if preserved:
            return f"{preserved}\n\n{managed_block}\n"

    header = [
        f"# {project_name}",
        "",
        "## Présentation",
        intro_text,
        "",
        managed_block,
        "",
    ]
    return "\n".join(header)
