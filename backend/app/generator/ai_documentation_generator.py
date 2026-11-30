from pathlib import Path
from typing import Any


LANGUAGE_NAMES = {
    "python": "Python",
    "javascript": "JavaScript / React",
    "typescript": "TypeScript",
    "css": "CSS",
}


def generate_ai_documentation(
    result: dict[str, Any],
    output_path: str
) -> str:
    """Genere une documentation Markdown organisee par langage."""

    documentation = result.get("documentation", [])

    grouped = {}
    for item in documentation:
        language = item.get("language", "unknown")
        grouped.setdefault(language, []).append(item)

    lines = [
        f"# Documentation IA - {result['project_name']}",
        "",
        "Documentation technique generee automatiquement par DocuGenius AI.",
        "",
        "## 1. Resume de l'analyse",
        "",
        f"- Projet : {result['project_name']}",
        f"- Fichiers parcourus : {result['scanned_files']}",
        f"- Elements detectes : {result['items_found']}",
        f"- Elements analyses : {result['items_analyzed']}",
        f"- Analyses reussies : {result['successful_items']}",
        f"- Analyses echouees : {result['failed_items']}",
        "",
        "## 2. Repartition par langage",
        "",
        "| Langage | Elements analyses | Reussites | Echecs |",
        "|---|---:|---:|---:|",
    ]

    for language, items in grouped.items():
        name = LANGUAGE_NAMES.get(language, language)
        success = sum(item.get("status") == "success" for item in items)
        failed = sum(item.get("status") == "error" for item in items)

        lines.append(
            f"| {name} | {len(items)} | {success} | {failed} |"
        )

    lines.extend([
        "",
        "## 3. Documentation detaillee",
        ""
    ])

    for language, items in grouped.items():
        language_name = LANGUAGE_NAMES.get(language, language)

        lines.extend([
            f"### {language_name}",
            ""
        ])

        for item in items:
            lines.extend([
                f"#### {item.get('name', 'Element sans nom')}",
                "",
                f"- **Type :** {item.get('kind', 'Inconnu')}",
                f"- **Langage :** {language_name}",
                f"- **Fichier :** `{item.get('file', 'Inconnu')}`",
                f"- **Ligne :** {item.get('line', 'Inconnue')}",
                ""
            ])

            if item.get("status") == "success":
                lines.extend([
                    item.get("documentation", ""),
                    ""
                ])
            else:
                lines.extend([
                    f"Erreur de generation : {item.get('error', 'Erreur inconnue')}",
                    ""
                ])

    if result.get("file_errors"):
        lines.extend([
            "## 4. Erreurs de lecture",
            ""
        ])

        for error in result["file_errors"]:
            lines.append(
                f"- `{error['file']}` : {error['error']}"
            )

        lines.append("")

    lines.extend([
        "---",
        "",
        "Document genere par **DocuGenius AI**.",
        ""
    ])

    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")

    return str(destination)
