
from pathlib import Path
from collections import Counter
import re


# =========================================================
# UTILITAIRES
# =========================================================

def is_uuid(value: str) -> bool:
    """Vérifie si le nom fourni ressemble à un UUID."""

    if not value:
        return False

    pattern = (
        r"^[0-9a-fA-F]{8}-"
        r"[0-9a-fA-F]{4}-"
        r"[0-9a-fA-F]{4}-"
        r"[0-9a-fA-F]{4}-"
        r"[0-9a-fA-F]{12}$"
    )

    return bool(re.match(pattern, value))


def get_project_name(analysis: dict) -> str:
    """Récupère un nom de projet lisible."""

    project_name = analysis.get("project_name")

    if project_name and not is_uuid(str(project_name)):
        return str(project_name)

    project_path = analysis.get("project_path")

    if project_path:
        folder_name = Path(project_path).name

        if folder_name and not is_uuid(folder_name):
            return folder_name

    return "Projet Python"


def clean_markdown(value) -> str:
    """Nettoie les valeurs pour leur affichage dans Markdown."""

    if value is None:
        return ""

    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def format_parameters(parameters) -> str:
    """Formate les paramètres d'une fonction ou d'une route."""

    if not parameters:
        return "Aucun"

    if isinstance(parameters, str):
        return clean_markdown(parameters)

    return ", ".join(
        clean_markdown(parameter)
        for parameter in parameters
    )


# =========================================================
# ARBORESCENCE DU PROJET
# =========================================================

def generate_project_tree(files: list) -> str:
    """Construit une arborescence simple à partir des fichiers analysés."""

    if not files:
        return "Aucun fichier Python détecté."

    paths = []

    for file_info in files:
        file_path = file_info.get("file", "")

        if file_path:
            paths.append(Path(file_path))

    if not paths:
        return "Arborescence indisponible."

    try:
        common_root = Path(
            __import__("os").path.commonpath(
                [str(path.parent) for path in paths]
            )
        )
    except (ValueError, OSError):
        common_root = None

    tree_lines = []
    directories = set()

    for path in sorted(paths, key=lambda item: str(item).lower()):

        try:
            relative_path = (
                path.relative_to(common_root)
                if common_root
                else Path(path.name)
            )
        except ValueError:
            relative_path = Path(path.name)

        parent = relative_path.parent

        current = Path()

        for part in parent.parts:
            current = current / part

            if str(current) not in directories:
                directories.add(str(current))
                tree_lines.append(f"{current.as_posix()}/")

        tree_lines.append(f"{relative_path.as_posix()}")

    return "\n".join(tree_lines)


# =========================================================
# DOCUMENTATION DES FONCTIONS
# =========================================================

def generate_functions_section(files: list) -> list:
    """Génère la documentation des fonctions Python."""

    lines = [
        "## Fonctions détectées",
        "",
    ]

    functions_found = False

    for file_info in files:

        functions = file_info.get("functions", [])

        if not functions:
            continue

        functions_found = True

        lines.extend([
            f"### Fichier : `{Path(file_info.get('file', '')).name}`",
            "",
            "| Fonction | Ligne | Paramètres | Type | Description |",
            "|---|---:|---|---|---|",
        ])

        for function in functions:

            name = clean_markdown(function.get("name", ""))
            line = function.get("line", "")
            parameters = format_parameters(
                function.get("parameters", [])
            )

            function_type = (
                "Asynchrone"
                if function.get("is_async", False)
                else "Normale"
            )

            description = clean_markdown(
                function.get("docstring") or "Non documentée"
            )

            lines.append(
                f"| `{name}` | {line} | {parameters} "
                f"| {function_type} | {description} |"
            )

        lines.append("")

    if not functions_found:
        lines.append("Aucune fonction détectée.")

    lines.append("")

    return lines


# =========================================================
# DOCUMENTATION DES CLASSES
# =========================================================

def generate_classes_section(files: list) -> list:
    """Génère la documentation des classes et de leurs méthodes."""

    lines = [
        "## Classes détectées",
        "",
    ]

    classes_found = False

    for file_info in files:

        classes = file_info.get("classes", [])

        if not classes:
            continue

        classes_found = True

        lines.append(
            f"### Fichier : `{Path(file_info.get('file', '')).name}`"
        )
        lines.append("")

        for class_info in classes:

            name = clean_markdown(class_info.get("name", ""))
            line = class_info.get("line", "")

            description = clean_markdown(
                class_info.get("docstring") or "Non documentée"
            )

            lines.extend([
                f"#### Classe `{name}`",
                "",
                f"- **Ligne :** {line}",
                f"- **Description :** {description}",
                "",
            ])

            methods = class_info.get("methods", [])

            if methods:

                lines.extend([
                    "| Méthode | Ligne | Paramètres | Description |",
                    "|---|---:|---|---|",
                ])

                for method in methods:

                    method_name = clean_markdown(
                        method.get("name", "")
                    )

                    method_line = method.get("line", "")

                    parameters = format_parameters(
                        method.get("parameters", [])
                    )

                    method_description = clean_markdown(
                        method.get("docstring") or "Non documentée"
                    )

                    lines.append(
                        f"| `{method_name}` | {method_line} "
                        f"| {parameters} | {method_description} |"
                    )

                lines.append("")

    if not classes_found:
        lines.append("Aucune classe détectée.")

    lines.append("")

    return lines


# =========================================================
# DOCUMENTATION DES API
# =========================================================

def generate_api_section(api_analysis: dict | None) -> list:
    """Génère la documentation des endpoints API détectés."""

    lines = [
        "## Documentation des API",
        "",
    ]

    if api_analysis is None:
        lines.extend([
            "L'analyse des API n'a pas été fournie.",
            "",
        ])
        return lines

    routes = api_analysis.get("routes", [])

    total_routes = api_analysis.get(
        "total_routes",
        len(routes)
    )

    lines.extend([
        f"**Nombre total d'endpoints :** {total_routes}",
        "",
        "| Méthode HTTP | Chemin | Fonction | Paramètres | Fichier |",
        "|---|---|---|---|---|",
    ])

    if routes:

        for route in routes:

            method = clean_markdown(
                route.get("method", "")
            )

            path = clean_markdown(
                route.get("path", "")
            )

            function = clean_markdown(
                route.get("function", "")
            )

            parameters = format_parameters(
                route.get("parameters", [])
            )

            file_name = clean_markdown(
                Path(route.get("file", "")).name
                if route.get("file")
                else "Non précisé"
            )

            lines.append(
                f"| `{method}` | `{path}` | `{function}` "
                f"| {parameters} | `{file_name}` |"
            )

    else:
        lines.append(
            "| — | — | — | — | — |"
        )

        lines.append("")
        lines.append("Aucun endpoint API n'a été détecté.")

    lines.append("")

    lines.append(
        "> Remarque : les routes présentées correspondent "
        "aux endpoints détectés automatiquement dans le code."
    )

    lines.append("")

    return lines


# =========================================================
# DOCUMENTATION DES IMPORTS
# =========================================================

def generate_dependencies_section(files: list) -> list:
    """Récupère les imports Python détectés."""

    lines = [
        "## Imports et dépendances détectés",
        "",
    ]

    imports = set()

    for file_info in files:

        for imported_module in file_info.get("imports", []):
            if imported_module:
                imports.add(str(imported_module))

    if imports:

        for imported_module in sorted(imports):
            lines.append(f"- `{clean_markdown(imported_module)}`")

    else:
        lines.append("Aucun import détecté.")

    lines.append("")

    lines.extend([
        "### Installation",
        "",
        "Créez un environnement virtuel :",
        "",
        "```bash",
        "python -m venv .venv",
        "```",
        "",
        "Activez l'environnement virtuel :",
        "",
        "Windows PowerShell :",
        "",
        "```powershell",
        ".\\.venv\\Scripts\\Activate.ps1",
        "```",
        "",
        "Linux / macOS :",
        "",
        "```bash",
        "source .venv/bin/activate",
        "```",
        "",
        "Installez les dépendances si un fichier `requirements.txt` existe :",
        "",
        "```bash",
        "pip install -r requirements.txt",
        "```",
        "",
    ])

    return lines


# =========================================================
# RESULTAT DE L'ANALYSE
# =========================================================

def generate_analysis_section(analysis: dict) -> list:

    total_files = analysis.get("total_files", 0)
    successful_files = analysis.get("successful_files", 0)
    error_files = analysis.get("error_files", 0)
    total_functions = analysis.get("total_functions", 0)
    total_classes = analysis.get("total_classes", 0)

    return [
        "## Résultat de l'analyse",
        "",
        "| Indicateur | Résultat |",
        "|---|---:|",
        f"| Fichiers analysés | {total_files} |",
        f"| Fichiers analysés avec succès | {successful_files} |",
        f"| Fichiers avec erreurs | {error_files} |",
        f"| Fonctions détectées | {total_functions} |",
        f"| Classes détectées | {total_classes} |",
        "",
    ]


# =========================================================
# GENERATION COMPLETE DU README
# =========================================================

def generate_readme(
    analysis: dict,
    api_analysis: dict | None = None
) -> str:
    """Génère un README Markdown complet."""

    project_name = get_project_name(analysis)

    files = analysis.get("files", [])

    lines = [
        f"# {project_name}",
        "",
        "## Présentation",
        "",
        f"Ce document présente la documentation automatique "
        f"du projet **{project_name}**.",
        "",
        "La documentation a été générée par **DocuGenius AI**, "
        "un agent intelligent de documentation automatique.",
        "",
        "## Technologies et analyse",
        "",
        "- Langage analysé : Python",
        "- Analyse statique : Python AST",
        "- Documentation : Markdown",
        "- Détection des fonctions et classes",
        "- Détection des endpoints API",
        "",
        "## Arborescence du projet",
        "",
        "```text",
        generate_project_tree(files),
        "```",
        "",
    ]

    lines.extend(
        generate_analysis_section(analysis)
    )

    lines.extend(
        generate_functions_section(files)
    )

    lines.extend(
        generate_classes_section(files)
    )

    lines.extend(
        generate_api_section(api_analysis)
    )

    lines.extend(
        generate_dependencies_section(files)
    )

    lines.extend([
        "## Conclusion",
        "",
        "Ce README a été généré automatiquement à partir "
        "de l'analyse du code source du projet.",
        "",
        "La documentation peut être enrichie en ajoutant "
        "des docstrings aux fonctions et aux classes.",
        "",
        "---",
        "",
        "*Documentation générée avec DocuGenius AI.*",
        "",
    ])

    return "\n".join(lines)


# =========================================================
# ENREGISTREMENT DU README
# =========================================================

def save_readme(
    analysis: dict,
    output_path: str,
    api_analysis: dict | None = None
) -> str:
    """Génère et enregistre le fichier README.md."""

    output = Path(output_path).expanduser().resolve()

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    content = generate_readme(
        analysis,
        api_analysis=api_analysis
    )

    output.write_text(
        content,
        encoding="utf-8"
    )

    return str(output)
