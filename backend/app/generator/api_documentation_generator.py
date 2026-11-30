from pathlib import Path


def generate_api_documentation(analysis: dict) -> str:
    lines = [
        "# Documentation API",
        "",
        f"Projet : {analysis['project_name']}",
        "",
        f"Nombre de fichiers Python : {analysis['total_python_files']}",
        f"Nombre de routes détectées : {analysis['total_routes']}",
        "",
        "## Endpoints",
        ""
    ]

    for route in analysis["routes"]:
        lines.extend([
            f"### {route['method']} {route['path']}",
            "",
            f"- **Fonction :** `{route['function']}`",
            f"- **Fichier :** `{route['file']}`",
            f"- **Ligne :** {route['line']}",
            f"- **Paramètres :** {', '.join(route['parameters']) or 'Aucun'}",
            ""
        ])

    return "\n".join(lines)


def save_api_documentation(analysis: dict, output_path: str) -> str:
    output = Path(output_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    content = generate_api_documentation(analysis)
    output.write_text(content, encoding="utf-8")

    return str(output)
