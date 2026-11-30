import ast
from pathlib import Path
from collections import defaultdict

IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__",
    "node_modules", "dist", "build", ".idea"
}

MAX_FILES = 500
MAX_FILE_SIZE = 1_000_000


def analyze_architecture(project_path: str) -> dict:
    root = Path(project_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Le dossier du projet est introuvable.")

    python_files = []
    modules = []
    dependencies = defaultdict(set)
    module_names = {}

    # 1. Parcourir les fichiers Python
    for file_path in root.rglob("*.py"):
        relative = file_path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if len(python_files) >= MAX_FILES:
            break

        try:
            if file_path.stat().st_size > MAX_FILE_SIZE:
                continue

            source = file_path.read_text(encoding="utf-8-sig")
            tree = ast.parse(source)

        except (OSError, SyntaxError, UnicodeDecodeError):
            continue

        parts = list(relative.with_suffix("").parts)

        if parts[-1] == "__init__":
            parts = parts[:-1]

        module_name = ".".join(parts)

        if not module_name:
            module_name = root.name

        python_files.append({
            "path": str(relative),
            "module": module_name,
            "tree": tree,
            "source": source
        })

        module_names[module_name] = str(relative)

    # 2. Analyser les modules et leurs imports
    for item in python_files:
        tree = item["tree"]
        imports = set()
        functions = []
        classes = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.add(node.module)

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)

            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)

        internal_dependencies = []

        for imported in imports:
            for known_module in module_names:
                if (
                    imported == known_module
                    or imported.startswith(known_module + ".")
                    or known_module.startswith(imported + ".")
                ):
                    if known_module != item["module"]:
                        internal_dependencies.append(known_module)
                        dependencies[item["module"]].add(known_module)

        modules.append({
            "file": item["path"],
            "module": item["module"],
            "directory": str(Path(item["path"]).parent),
            "functions": sorted(set(functions)),
            "classes": sorted(set(classes)),
            "imports": sorted(imports),
            "internal_dependencies": sorted(set(internal_dependencies))
        })

    # 3. Regrouper les modules par dossier
    components = defaultdict(list)

    for module in modules:
        directory = module["directory"]

        if directory == ".":
            directory = "Racine du projet"

        components[directory].append(module["module"])

    # 4. Construire le graphe des dépendances
    dependency_graph = []

    for module, imported_modules in sorted(dependencies.items()):
        for imported_module in sorted(imported_modules):
            dependency_graph.append({
                "source": module,
                "target": imported_module
            })

    return {
        "project_name": root.name,
        "project_path": str(root),
        "total_python_files": len(python_files),
        "total_modules": len(modules),
        "total_components": len(components),
        "components": dict(components),
        "modules": modules,
        "dependency_graph": dependency_graph
    }


def generate_architecture_document(analysis: dict, output_path: str) -> str:
    lines = [
        f"# Architecture du projet {analysis['project_name']}",
        "",
        "## 1. Présentation générale",
        "",
        f"Le projet **{analysis['project_name']}** contient "
        f"{analysis['total_python_files']} fichiers Python, "
        f"{analysis['total_modules']} modules et "
        f"{analysis['total_components']} composants.",
        "",
        "Cette documentation est générée automatiquement "
        "à partir de l'analyse statique du code source.",
        "",
        "## 2. Organisation des composants",
        ""
    ]

    for directory, module_list in sorted(analysis["components"].items()):
        lines.append(f"### {directory}")

        for module in sorted(module_list):
            lines.append(f"- `{module}`")

        lines.append("")

    lines.extend([
        "## 3. Description des modules",
        ""
    ])

    for module in analysis["modules"]:
        lines.extend([
            f"### `{module['module']}`",
            "",
            f"- **Fichier :** `{module['file']}`",
            f"- **Classes :** {len(module['classes'])}",
            f"- **Fonctions :** {len(module['functions'])}",
            f"- **Dépendances internes :** "
            f"{len(module['internal_dependencies'])}",
            ""
        ])

        if module["classes"]:
            lines.append("**Classes :**")

            for class_name in module["classes"]:
                lines.append(f"- `{class_name}`")

            lines.append("")

        if module["functions"]:
            lines.append("**Fonctions :**")

            for function_name in module["functions"]:
                lines.append(f"- `{function_name}()`")

            lines.append("")

        if module["internal_dependencies"]:
            lines.append("**Dépendances internes :**")

            for dependency in module["internal_dependencies"]:
                lines.append(f"- `{dependency}`")

            lines.append("")

    lines.extend([
        "## 4. Relations entre les modules",
        ""
    ])

    if analysis["dependency_graph"]:
        for edge in analysis["dependency_graph"]:
            lines.append(
                f"- `{edge['source']}` dépend de "
                f"`{edge['target']}`."
            )
    else:
        lines.append("Aucune dépendance interne détectée.")

    lines.extend([
        "",
        "## 5. Schéma des dépendances",
        "",
        "```mermaid",
        "graph TD"
    ])

    for edge in analysis["dependency_graph"]:
        source = edge["source"].replace(".", "_")
        target = edge["target"].replace(".", "_")

        lines.append(f'    {source}["{edge["source"]}"] --> {target}["{edge["target"]}"]')

    if not analysis["dependency_graph"]:
        lines.append('    A["Projet"]')

    lines.extend([
        "```",
        "",
        "## 6. Limites de l'analyse",
        "",
        "- Analyse statique des fichiers Python uniquement.",
        "- Les imports dynamiques ne sont pas détectés.",
        "- Les dépendances externes ne sont pas représentées "
        "dans le graphe interne.",
        "- Les relations détectées ne prouvent pas un flux "
        "d'exécution réel.",
        ""
    ])

    destination = Path(output_path).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")

    return str(destination)
