"""Module 3 — Détection statique des endpoints API (FastAPI, Flask et JS/TS Express)."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

from app.analyzer.ts_analyzer import extract_js_ts_endpoints

FASTAPI_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}
PATH_PARAM_PATTERN = re.compile(r"\{([^}:]+)(?::[^}]+)?\}|<(?:\w+:)?(\w+)>|:([A-Za-z_][A-Za-z0-9_]*)")


def _extract_path_params(path: str) -> list[str]:
    """Extrait les paramètres de chemin depuis une URL FastAPI ({id}), Flask (<id>) ou Express (:id)."""
    params: list[str] = []
    for match in PATH_PARAM_PATTERN.finditer(path):
        name = match.group(1) or match.group(2) or match.group(3)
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


def _join_paths(prefix: str, path: str) -> str:
    if not prefix:
        return path
    p1 = "/" + prefix.strip("/")
    p2 = path.strip("/")
    return f"{p1}/{p2}" if p2 else p1


def _extract_pydantic_models(tree: ast.AST) -> dict[str, dict[str, Any]]:
    """Extrait statiquement les classes héritant de BaseModel / SQLModel et leurs champs."""
    models: dict[str, dict[str, Any]] = {}
    for node in getattr(tree, "body", []):
        if not isinstance(node, ast.ClassDef):
            continue
        bases = {_unparse_safe(b).split(".")[-1] for b in node.bases}
        if not (bases & {"BaseModel", "SQLModel"}):
            continue
        fields: list[dict[str, Any]] = []
        for child in node.body:
            if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
                fields.append(
                    {
                        "name": child.target.id,
                        "type": _unparse_safe(child.annotation),
                        "required": child.value is None,
                    }
                )
        models[node.name] = {"name": node.name, "fields": fields}
    return models


def _extract_router_prefixes(tree: ast.AST) -> dict[str, str]:
    """Détecte `router = APIRouter(prefix='/api')` ou `bp = Blueprint(..., url_prefix='/tasks')`."""
    prefixes: dict[str, str] = {}
    for node in getattr(tree, "body", []):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or not isinstance(node.value, ast.Call):
            continue
        callee = _unparse_safe(node.value.func).split(".")[-1]
        if callee not in {"APIRouter", "Blueprint"}:
            continue
        for kw in node.value.keywords:
            if kw.arg in {"prefix", "url_prefix"} and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                prefixes[target.id] = kw.value.value
    return prefixes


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


def _extract_status_code(decorator: ast.Call) -> int:
    for kw in decorator.keywords:
        if kw.arg == "status_code" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, int):
            return kw.value.value
    return 200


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

    local_models = set(_extract_pydantic_models(tree).keys())
    known_models = (pydantic_models or set()) | local_models
    router_prefixes = _extract_router_prefixes(tree)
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

            raw_url = decorator.args[0].value
            if not isinstance(raw_url, str):
                continue

            owner_name = _unparse_safe(decorator.func.value)
            url_path = _join_paths(router_prefixes.get(owner_name, ""), raw_url)

            if attr_name == "route":
                framework = "Flask"
                http_methods = _extract_flask_methods(decorator)
            else:
                framework = "FastAPI"
                http_methods = [attr_name.upper()]

            path_params = _extract_path_params(url_path)
            path_param_types: dict[str, str] = {}
            query_params: list[dict[str, str]] = []
            request_body: str = "none"

            all_args = list(node.args.args) + list(node.args.kwonlyargs)
            for arg in all_args:
                if arg.arg in {"self", "cls"}:
                    continue
                arg_type = _unparse_safe(arg.annotation)
                if arg.arg in path_params:
                    path_param_types[arg.arg] = arg_type
                    continue
                if arg_type in known_models or (
                    arg_type != "unknown"
                    and arg_type[0:1].isupper()
                    and arg_type not in {"str", "int", "float", "bool", "dict", "list"}
                    and not arg_type.startswith(("Optional[", "list[", "dict[", "Union["))
                ):
                    request_body = arg_type
                else:
                    query_params.append({"name": arg.arg, "type": arg_type})

            response_type = _extract_response_model(decorator, node)
            status_code = _extract_status_code(decorator)

            for method in http_methods:
                endpoints.append(
                    {
                        "file_path": file_path,
                        "framework": framework,
                        "method": method,
                        "path": url_path,
                        "function_name": node.name,
                        "path_parameters": path_params,
                        "path_parameter_types": path_param_types,
                        "query_parameters": query_params,
                        "request_body": request_body,
                        "response_type": response_type,
                        "status_code": status_code,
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
    """Détecte tous les endpoints API et schémas Pydantic dans les fichiers Python et JS/TS d'un projet."""
    root = Path(project_path).expanduser().resolve()
    python_sources: list[tuple[str, str]] = []
    schemas: dict[str, dict[str, Any]] = {}

    for rel_file in python_files:
        file_path = root / rel_file
        try:
            source = file_path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        python_sources.append((rel_file, source))
        try:
            tree = ast.parse(source)
            schemas.update(_extract_pydantic_models(tree))
        except SyntaxError:
            pass

    known_model_names = set(schemas.keys())
    all_endpoints: list[dict[str, Any]] = []
    for rel_file, source in python_sources:
        all_endpoints.extend(
            detect_endpoints_in_source(source, rel_file, pydantic_models=known_model_names)
        )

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
        "schemas": schemas,
    }
