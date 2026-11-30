import ast
import re
from pathlib import Path
from typing import Any

IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules",
    "dist", "build", ".idea", ".pytest_cache", ".mypy_cache",
    "uploads"
}

EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx"}

HTTP_METHODS = {
    "get", "post", "put", "patch", "delete",
    "options", "head", "websocket"
}

JS_ROUTE_PATTERN = re.compile(
    r"""\b(?:app|router|server)\s*\.\s*
    (get|post|put|patch|delete|options|head|websocket)
    \s*\(\s*(['"`])([^'"`]+)\2""",
    re.IGNORECASE | re.VERBOSE
)

JS_CHAIN_PATTERN = re.compile(
    r"""\.route\s*\(\s*(['"`])([^'"`]+)\1\s*\)
    ((?:\s*\.\s*(?:get|post|put|patch|delete|options|head)
    \s*\([^)]*\))+ )""",
    re.IGNORECASE | re.VERBOSE
)


def _parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    args = node.args
    names = [
        arg.arg for arg in (
            args.posonlyargs + args.args + args.kwonlyargs
        )
    ]

    if args.vararg:
        names.append(args.vararg.arg)
    if args.kwarg:
        names.append(args.kwarg.arg)

    return [name for name in names if name not in {"self", "cls"}]


def _decorator_path(decorator: ast.Call) -> str:
    for keyword in decorator.keywords:
        if keyword.arg in {"path", "rule"}:
            if isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)

    if decorator.args and isinstance(decorator.args[0], ast.Constant):
        return str(decorator.args[0].value)

    return "/"


def _decorator_methods(decorator: ast.Call, default: list[str]) -> list[str]:
    for keyword in decorator.keywords:
        if keyword.arg == "methods":
            value = keyword.value

            if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
                methods = [
                    item.value.lower()
                    for item in value.elts
                    if isinstance(item, ast.Constant)
                    and isinstance(item.value, str)
                ]
                return [m for m in methods if m in HTTP_METHODS]

            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                method = value.value.lower()
                return [method] if method in HTTP_METHODS else []

    return default


def extract_python_routes(source: str, relative_path: str):
    routes = []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return routes

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue

            func = decorator.func
            if not isinstance(func, ast.Attribute):
                continue

            decorator_name = func.attr.lower()

            if decorator_name in {"route", "api_route"}:
                default_methods = ["get"]
                methods = _decorator_methods(decorator, default_methods)
                path = _decorator_path(decorator)

            elif decorator_name in HTTP_METHODS:
                methods = [decorator_name]
                path = _decorator_path(decorator)

            else:
                continue

            for method in methods:
                routes.append({
                    "file": relative_path,
                    "method": method.upper(),
                    "path": path,
                    "function": node.name,
                    "line": node.lineno,
                    "parameters": _parameters(node),
                    "description": ast.get_docstring(node) or "",
                    "language": "python"
                })

    return routes


def _javascript_handler_name(tail: str) -> str:
    patterns = [
        r"""(?:async\s+)?function\s+([A-Za-z_$][\w$]*)""",
        r"""\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=""",
        r""",\s*([A-Za-z_$][\w$]*)\s*(?:,|\))""",
    ]

    for pattern in patterns:
        match = re.search(pattern, tail)
        if match:
            name = match.group(1)
            if name not in {"req", "res", "request", "response"}:
                return name

    return "handler"



def extract_javascript_routes(source: str, relative_path: str):
    routes = []

    # Routes Express classiques : app.get(), router.post(), etc.
    for match in JS_ROUTE_PATTERN.finditer(source):
        method = match.group(1).upper()
        route_path = match.group(3)
        line = source.count("\n", 0, match.start()) + 1
        tail = source[match.end():match.end() + 500]

        routes.append({
            "file": relative_path,
            "method": method,
            "path": route_path,
            "function": _javascript_handler_name(tail),
            "line": line,
            "parameters": ["req", "res"],
            "description": "",
            "language": "javascript"
        })

    # Routes Express en cha?ne : router.route("/path").get().post()
    route_pattern = re.compile(
        r"""\.route\s*\(\s*(['"`])([^'"`]+)\1\s*\)""",
        re.IGNORECASE
    )

    for match in route_pattern.finditer(source):
        route_path = match.group(2)
        line = source.count("\n", 0, match.start()) + 1
        tail = source[match.end():match.end() + 2000]

        next_route = re.search(
            r"\b(?:app|router|server)\s*\.\s*"
            r"(?:route|get|post|put|patch|delete|options|head)\s*\(",
            tail,
            re.IGNORECASE
        )

        if next_route:
            tail = tail[:next_route.start()]

        for method_match in re.finditer(
            r"\.\s*(get|post|put|patch|delete|options|head)\s*\(",
            tail,
            re.IGNORECASE
        ):
            method = method_match.group(1).upper()
            handler_tail = tail[method_match.end():method_match.end() + 500]

            routes.append({
                "file": relative_path,
                "method": method,
                "path": route_path,
                "function": _javascript_handler_name(handler_tail),
                "line": line,
                "parameters": ["req", "res"],
                "description": "",
                "language": "javascript"
            })

    return routes

def analyze_project_apis(project_path: str) -> dict[str, Any]:
    root = Path(project_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Le dossier du projet est introuvable.")

    routes = []
    file_errors = []
    scanned_files = 0

    for file_path in root.rglob("*"):
        if not file_path.is_file() or file_path.is_symlink():
            continue

        relative = file_path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if file_path.suffix.lower() not in EXTENSIONS:
            continue

        try:
            if file_path.stat().st_size > 1_000_000:
                continue

            source = file_path.read_text(encoding="utf-8-sig")
            scanned_files += 1

            if file_path.suffix.lower() == ".py":
                try:
                    ast.parse(source)
                except SyntaxError as error:
                    file_errors.append({
                        "file": relative.as_posix(),
                        "error": f"Erreur de syntaxe ligne {error.lineno}: {error.msg}"
                    })
                    continue

                routes.extend(
                    extract_python_routes(source, relative.as_posix())
                )
            else:
                routes.extend(
                    extract_javascript_routes(source, relative.as_posix())
                )

        except (OSError, UnicodeDecodeError) as error:
            file_errors.append({
                "file": relative.as_posix(),
                "error": str(error)
            })

    unique_routes = []
    seen = set()

    for route in routes:
        key = (
            route["file"],
            route["method"],
            route["path"],
            route["function"],
            route["line"]
        )

        if key not in seen:
            seen.add(key)
            unique_routes.append(route)

    return {
        "project_name": root.name,
        "scanned_files": scanned_files,
        "total_routes": len(unique_routes),
        "routes": unique_routes,
        "file_errors": file_errors
    }
