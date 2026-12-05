"""Module 3 — Détection statique des endpoints API FastAPI et Flask."""

import ast
import re
from pathlib import Path
from typing import Any

from app.analyzer.ts_analyzer import extract_js_ts_endpoints

FASTAPI_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}
PATH_PARAM_PATTERN = re.compile(r"\{([^}:]+)(?::[^}]+)?\}|<(?:\w+:)?(\w+)>")


def _extract_path_params(path: str) -> list[str]:
    """Extrait les paramètres de chemin depuis une URL FastAPI ({id}) ou Flask (<id>)."""
    params: list[str] = []
    for match in PATH_PARAM_PATTERN.finditer(path):
        name = match.group(1) or match.group(2)
        if name:
            params.append(name)
    return params


def _unparse_safe(node: ast.AST | None) -> str:
    if node is None:
        return "unknown"
    try:
        return ast.unparse(node)
    except Exception:
        return "unknown"


def _extract_flask_methods(decorator: ast.Call) -> list[str]:
    """Extrait les méthodes HTTP d'un décorateur Flask @app.route(..., methods=[...])."""
    for kw in decorator.keywords:
        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple, ast.Set)):
            methods = [
                elt.value.upper()
                for elt in kw.value.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            ]
            if methods:
                return methods
    return ["GET"]


def _extract_response_model(decorator: ast.Call, node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Extrait response_model du décorateur ou l'annotation de retour de la fonction."""
    for kw in decorator.keywords:
        if kw.arg == "response_model":
            return _unparse_safe(kw.value)
    if node.returns is not None:
        return _unparse_safe(node.returns)
    return "unknown"


def detect_endpoints_in_source(
    source: str,
    file_path: str,
    pydantic_models: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Analyse statiquement un fichier Python pour en extraire les endpoints FastAPI et Flask."""
    if not source.strip():
        return []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    known_models = pydantic_models or set()
    endpoints: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                continue

            attr_name = decorator.func.attr.lower()
            if attr_name not in FASTAPI_METHODS and attr_name != "route":
                continue

            if not decorator.args or not isinstance(decorator.args[0], ast.Constant):
                continue

            url_path = decorator.args[0].value
            if not isinstance(url_path, str):
                continue

            if attr_name == "route":
                framework = "Flask"
                http_methods = _extract_flask_methods(decorator)
            else:
                framework = "FastAPI"
                http_methods = [attr_name.upper()]

            path_params = _extract_path_params(url_path)
            query_params: list[dict[str, str]] = []
            request_body: str = "none"

            for arg in node.args.args:
                if arg.arg in {"self", "cls"}:
                    continue
                arg_type = _unparse_safe(arg.annotation)
                if arg.arg in path_params:
                    continue
                if arg_type in known_models or (
                    arg_type != "unknown" and arg_type[0:1].isupper() and arg_type not in {"str", "int", "float", "bool", "dict", "list"}
                ):
                    request_body = arg_type
                else:
                    query_params.append({"name": arg.arg, "type": arg_type})

            response_type = _extract_response_model(decorator, node)

            for method in http_methods:
                endpoints.append(
                    {
                        "file_path": file_path,
                        "framework": framework,
                        "method": method,
                        "path": url_path,
                        "function_name": node.name,
                        "path_parameters": path_params,
                        "query_parameters": query_params,
                        "request_body": request_body,
                        "response_type": response_type,
                        "docstring": ast.get_docstring(node) or "unknown",
                        "line": node.lineno,
                    }
                )

    return endpoints


def detect_project_endpoints(
    project_path: str | Path,
    python_files: list[str],
    js_ts_files: list[str] | None = None,
) -> dict[str, Any]:
    """Détecte tous les endpoints API dans les fichiers Python et JS/TS d'un projet."""
    root = Path(project_path).expanduser().resolve()
    all_endpoints: list[dict[str, Any]] = []

    for rel_file in python_files:
        file_path = root / rel_file
        try:
            source = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        all_endpoints.extend(detect_endpoints_in_source(source, rel_file))

    for rel_file in js_ts_files or []:
        file_path = root / rel_file
        try:
            source = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        all_endpoints.extend(extract_js_ts_endpoints(source, rel_file))

    return {
        "project_name": root.name,
        "total_endpoints": len(all_endpoints),
        "endpoints": all_endpoints,
    }
