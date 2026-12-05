"""Module 2 — Analyse statique Python AST et extraction des commentaires (sans jamais exécuter le code)."""

import ast
import io
import tokenize
from pathlib import Path
from typing import Any


def extract_python_comments(source: str) -> list[dict[str, Any]]:
    """Extrait les commentaires Python (# ...) avec leur numéro de ligne sans exécuter le code."""
    comments: list[dict[str, Any]] = []
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                text = tok.string.lstrip("#").strip()
                if text:
                    comments.append({"line": tok.start[0], "text": text})
    except (tokenize.TokenError, IndentationError):
        pass
    return comments


def _unparse_safe(node: ast.AST | None) -> str | None:
    """Convertit un nœud AST en chaîne lisible, ou None si absent."""
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _extract_parameters(args: ast.arguments) -> tuple[list[dict[str, Any]], list[str]]:
    """Extrait la liste détaillée des paramètres (nom, type, valeur par défaut) et leurs noms."""
    params: list[dict[str, Any]] = []
    names: list[str] = []

    positional = list(args.posonlyargs) + list(args.args)
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)

    for arg, default_node in zip(positional, defaults):
        params.append(
            {
                "name": arg.arg,
                "type": _unparse_safe(arg.annotation),
                "default": _unparse_safe(default_node),
            }
        )
        names.append(arg.arg)

    if args.vararg:
        params.append(
            {
                "name": f"*{args.vararg.arg}",
                "type": _unparse_safe(args.vararg.annotation),
                "default": None,
            }
        )
        names.append(f"*{args.vararg.arg}")

    for kwarg, kw_default in zip(args.kwonlyargs, args.kw_defaults):
        params.append(
            {
                "name": kwarg.arg,
                "type": _unparse_safe(kwarg.annotation),
                "default": _unparse_safe(kw_default),
            }
        )
        names.append(kwarg.arg)

    if args.kwarg:
        params.append(
            {
                "name": f"**{args.kwarg.arg}",
                "type": _unparse_safe(args.kwarg.annotation),
                "default": None,
            }
        )
        names.append(f"**{args.kwarg.arg}")

    return params, names


def _build_signature(name: str, params_detail: list[dict[str, Any]], return_type: str | None) -> str:
    """Construit une signature Python lisible."""
    parts: list[str] = []
    for p in params_detail:
        part = p["name"]
        if p["type"]:
            part += f": {p['type']}"
        if p["default"] is not None:
            part += f" = {p['default']}"
        parts.append(part)
    sig = f"{name}({', '.join(parts)})"
    if return_type:
        sig += f" -> {return_type}"
    return sig


def _extract_function_info(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    is_method: bool = False,
) -> dict[str, Any]:
    """Extrait les métadonnées complètes d'une fonction ou méthode."""
    params_detail, param_names = _extract_parameters(node.args)
    return_type = _unparse_safe(node.returns)
    decorators = [_unparse_safe(d) for d in node.decorator_list if _unparse_safe(d)]

    nested_functions: list[str] = []
    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nested_functions.append(child.name)

    return {
        "name": node.name,
        "signature": _build_signature(node.name, params_detail, return_type),
        "parameters": param_names,
        "parameters_detail": params_detail,
        "return_type": return_type,
        "docstring": ast.get_docstring(node),
        "decorators": decorators,
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "is_method": is_method,
        "nested_functions": nested_functions,
        "start_line": node.lineno,
        "end_line": getattr(node, "end_lineno", node.lineno),
    }


def _extract_class_info(node: ast.ClassDef) -> dict[str, Any]:
    """Extrait les métadonnées d'une classe (méthodes, attributs, héritage, classes imbriquées)."""
    bases = [_unparse_safe(b) for b in node.bases if _unparse_safe(b)]
    decorators = [_unparse_safe(d) for d in node.decorator_list if _unparse_safe(d)]
    methods: list[dict[str, Any]] = []
    attributes: set[str] = set()
    nested_classes: list[str] = []

    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods.append(_extract_function_info(child, is_method=True))
            for sub in ast.walk(child):
                if (
                    isinstance(sub, ast.Attribute)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == "self"
                ):
                    attributes.add(sub.attr)
        elif isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            attributes.add(child.target.id)
        elif isinstance(child, ast.Assign):
            for target in child.targets:
                if isinstance(target, ast.Name):
                    attributes.add(target.id)
        elif isinstance(child, ast.ClassDef):
            nested_classes.append(child.name)

    return {
        "name": node.name,
        "docstring": ast.get_docstring(node),
        "bases": bases,
        "decorators": decorators,
        "attributes": sorted(attributes),
        "methods": methods,
        "nested_classes": nested_classes,
        "start_line": node.lineno,
        "end_line": getattr(node, "end_lineno", node.lineno),
    }


def analyze_python_source(source: str, file_path: str) -> dict[str, Any]:
    """Analyse une chaîne de code source Python et retourne une structure JSON."""
    if not source.strip():
        return {
            "file_path": file_path,
            "module_name": Path(file_path).stem,
            "language": "Python",
            "status": "empty",
            "lines": 0,
            "module_docstring": None,
            "comments": [],
            "imports": [],
            "dependencies": [],
            "functions": [],
            "classes": [],
            "error": None,
        }

    comments = extract_python_comments(source)

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {
            "file_path": file_path,
            "module_name": Path(file_path).stem,
            "language": "Python",
            "status": "syntax_error",
            "lines": len(source.splitlines()),
            "module_docstring": None,
            "comments": comments,
            "imports": [],
            "dependencies": [],
            "functions": [],
            "classes": [],
            "error": f"Ligne {exc.lineno}: {exc.msg}",
        }

    imports: list[str] = []
    dependencies: set[str] = set()
    functions: list[dict[str, Any]] = []
    classes: list[dict[str, Any]] = []

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
                dependencies.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            module_name = node.module or ""
            if module_name:
                imports.append(module_name)
                dependencies.add(module_name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(_extract_function_info(node, is_method=False))
        elif isinstance(node, ast.ClassDef):
            classes.append(_extract_class_info(node))

    return {
        "file_path": file_path,
        "module_name": Path(file_path).stem,
        "language": "Python",
        "status": "success",
        "lines": len(source.splitlines()),
        "module_docstring": ast.get_docstring(tree),
        "comments": comments,
        "imports": sorted(set(imports)),
        "dependencies": sorted(dependencies),
        "functions": functions,
        "classes": classes,
        "error": None,
    }


def analyze_python_file(file_path: Path, root_path: Path | None = None) -> dict[str, Any]:
    """Lit un fichier Python sur disque et lance l'analyse AST."""
    rel_path = (
        file_path.relative_to(root_path).as_posix()
        if root_path is not None
        else file_path.as_posix()
    )
    try:
        source = file_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return {
            "file_path": rel_path,
            "module_name": file_path.stem,
            "language": "Python",
            "status": "read_error",
            "lines": 0,
            "module_docstring": None,
            "comments": [],
            "imports": [],
            "dependencies": [],
            "functions": [],
            "classes": [],
            "error": str(exc),
        }
    return analyze_python_source(source, rel_path)
