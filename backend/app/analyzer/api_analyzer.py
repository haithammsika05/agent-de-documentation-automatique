
import ast
from pathlib import Path
from typing import Any


IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".idea",
    ".pytest_cache",
    ".mypy_cache",
}

HTTP_METHODS = {
    "get",
    "post",
    "put",
    "patch",
    "delete",
    "options",
    "head",
    "websocket",
}


def extract_routes(source: str, relative_path: str) -> list[dict[str, Any]]:
    """Extrait les routes FastAPI déclarées avec des décorateurs."""

    tree = ast.parse(source)
    routes = []

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue

            if not isinstance(decorator.func, ast.Attribute):
                continue

            method = decorator.func.attr.lower()

            if method not in HTTP_METHODS:
                continue

            if not decorator.args:
                continue

            path_node = decorator.args[0]

            if not isinstance(path_node, ast.Constant):
                continue

            if not isinstance(path_node.value, str):
                continue

            parameters = [
                arg.arg
                for arg in node.args.args
                if arg.arg not in {"self", "cls"}
            ]

            routes.append({
                "file": relative_path,
                "method": method.upper(),
                "path": path_node.value,
                "function": node.name,
                "line": node.lineno,
                "parameters": parameters,
                "description": ast.get_docstring(node) or ""
            })

    return routes


def analyze_project_apis(project_path: str) -> dict[str, Any]:
    """Analyse les routes API présentes dans les fichiers Python."""

    root = Path(project_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Le dossier du projet est introuvable.")

    routes = []
    file_errors = []
    scanned_files = 0

    for file_path in root.rglob("*.py"):
        relative = file_path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if file_path.is_symlink():
            continue

        try:
            if file_path.stat().st_size > 1_000_000:
                continue

            source = file_path.read_text(encoding="utf-8-sig")
            scanned_files += 1

            try:
                routes.extend(
                    extract_routes(source, relative.as_posix())
                )
            except SyntaxError as error:
                file_errors.append({
                    "file": relative.as_posix(),
                    "error": str(error)
                })

        except (OSError, UnicodeDecodeError) as error:
            file_errors.append({
                "file": relative.as_posix(),
                "error": str(error)
            })

    return {
        "project_name": root.name,
        "scanned_files": scanned_files,
        "total_routes": len(routes),
        "routes": routes,
        "file_errors": file_errors
    }
