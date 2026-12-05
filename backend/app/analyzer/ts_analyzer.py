"""Analyse statique JavaScript / TypeScript via tree-sitter (sans jamais exécuter le code)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from tree_sitter import Language, Node, Parser
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts

_PARSERS: dict[str, Parser] = {}
HTTP_METHODS_JS = {"get", "post", "put", "delete", "patch", "options", "head"}
EXPRESS_PARAM_RE = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)|\{([^}:]+)\}")


def _get_parser(ext: str) -> tuple[Parser, str]:
    """Retourne `(parser, language_label)` adapté à l'extension JS/JSX/TS/TSX."""
    ext_lower = ext.lower()
    if ext_lower == ".tsx":
        key, label = "tsx", "TypeScript"
        if key not in _PARSERS:
            _PARSERS[key] = Parser(Language(tsts.language_tsx()))
        return _PARSERS[key], label
    if ext_lower == ".ts":
        key, label = "ts", "TypeScript"
        if key not in _PARSERS:
            _PARSERS[key] = Parser(Language(tsts.language_typescript()))
        return _PARSERS[key], label
    key, label = "js", "JavaScript"
    if key not in _PARSERS:
        _PARSERS[key] = Parser(Language(tsjs.language()))
    return _PARSERS[key], label


def _node_text(src_bytes: bytes, node: Node | None) -> str:
    if node is None:
        return ""
    return src_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="ignore")


def _clean_comment(raw: str) -> str:
    text = raw.strip()
    if text.startswith("/**"):
        text = text[3:-2] if text.endswith("*/") else text[3:]
        lines = [re.sub(r"^\s*\*\s?", "", ln).strip() for ln in text.splitlines()]
        return "\n".join(ln for ln in lines if ln).strip()
    if text.startswith("/*"):
        text = text[2:-2] if text.endswith("*/") else text[2:]
        return "\n".join(ln.strip(" *") for ln in text.splitlines() if ln.strip(" *")).strip()
    if text.startswith("//"):
        return text[2:].strip()
    return text


def _preceding_jsdoc(src_bytes: bytes, stmt_node: Node) -> str | None:
    """Retourne le commentaire JSDoc précédant immédiatement un nœud s'il existe."""
    prev = stmt_node.prev_sibling
    if prev is not None and prev.type == "comment":
        raw = _node_text(src_bytes, prev)
        if raw.startswith("/**") or raw.startswith("//"):
            cleaned = _clean_comment(raw)
            return cleaned or None
    return None


def _extract_js_parameters(src_bytes: bytes, params_node: Node | None) -> tuple[list[dict[str, Any]], list[str]]:
    """Extrait les paramètres formels JS/TS (nom, annotation de type, défaut)."""
    details: list[dict[str, Any]] = []
    names: list[str] = []
    if params_node is None:
        return details, names

    for child in params_node.children:
        if child.type in {"(", ")", ","}:
            continue
        raw = _node_text(src_bytes, child).strip()
        if not raw:
            continue

        param_name = raw
        param_type: str | None = None
        param_default: str | None = None

        # Exemples : "id: number = 1", "b?: number", "...rest: any[]"
        if "=" in raw:
            left, right = raw.split("=", 1)
            param_default = right.strip()
            raw_left = left.strip()
        else:
            raw_left = raw

        if ":" in raw_left:
            pname, ptype = raw_left.split(":", 1)
            param_name = pname.strip().rstrip("?")
            param_type = ptype.strip()
        else:
            param_name = raw_left.rstrip("?").strip()

        details.append({"name": param_name, "type": param_type, "default": param_default})
        names.append(param_name)

    return details, names


def _build_js_signature(
    name: str,
    params_detail: list[dict[str, Any]],
    return_type: str | None,
    is_async: bool = False,
) -> str:
    parts: list[str] = []
    for p in params_detail:
        s = p["name"]
        if p.get("type"):
            s += f": {p['type']}"
        if p.get("default") is not None:
            s += f" = {p['default']}"
        parts.append(s)
    prefix = "async " if is_async else ""
    sig = f"{prefix}{name}({', '.join(parts)})"
    if return_type:
        sig += f": {return_type}"
    return sig


def _extract_return_type(src_bytes: bytes, fn_node: Node) -> str | None:
    for child in fn_node.children:
        if child.type == "type_annotation":
            raw = _node_text(src_bytes, child).lstrip(":").strip()
            return raw or None
    return None


def _function_record(
    src_bytes: bytes,
    fn_node: Node,
    name: str,
    doc_anchor: Node,
    is_method: bool = False,
) -> dict[str, Any]:
    params_node = fn_node.child_by_field_name("parameters")
    if params_node is None:
        for ch in fn_node.children:
            if ch.type == "formal_parameters":
                params_node = ch
                break
    params_detail, param_names = _extract_js_parameters(src_bytes, params_node)
    return_type = _extract_return_type(src_bytes, fn_node)
    is_async = any(ch.type == "async" for ch in fn_node.children)

    return {
        "name": name,
        "signature": _build_js_signature(name, params_detail, return_type, is_async=is_async),
        "parameters": param_names,
        "parameters_detail": params_detail,
        "return_type": return_type,
        "docstring": _preceding_jsdoc(src_bytes, doc_anchor),
        "decorators": [],
        "is_async": is_async,
        "is_method": is_method,
        "nested_functions": [],
        "start_line": fn_node.start_point[0] + 1,
        "end_line": fn_node.end_point[0] + 1,
    }


def _collect_all_nodes(node: Node) -> list[Node]:
    nodes: list[Node] = [node]
    for child in node.children:
        nodes.extend(_collect_all_nodes(child))
    return nodes


def analyze_js_ts_source(source: str, file_path: str) -> dict[str, Any]:
    """Analyse statiquement du code JavaScript / TypeScript via tree-sitter."""
    ext = Path(file_path).suffix or ".js"
    parser, language_label = _get_parser(ext)

    if not source.strip():
        return {
            "file_path": file_path,
            "module_name": Path(file_path).stem,
            "language": language_label,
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

    src_bytes = source.encode("utf-8", errors="ignore")
    tree = parser.parse(src_bytes)
    root = tree.root_node

    comments: list[dict[str, Any]] = []
    imports: list[str] = []
    dependencies: set[str] = set()
    functions: list[dict[str, Any]] = []
    classes: list[dict[str, Any]] = []

    all_nodes = _collect_all_nodes(root)
    has_syntax_error = any(n.type == "ERROR" or n.is_missing for n in all_nodes)

    for node in all_nodes:
        if node.type == "comment":
            cleaned = _clean_comment(_node_text(src_bytes, node))
            if cleaned:
                comments.append({"line": node.start_point[0] + 1, "text": cleaned})

    # Extraction des éléments top-level (avec dépliage de export_statement)
    for top in root.children:
        doc_anchor = top
        stmt = top
        if top.type == "export_statement":
            inner = next(
                (
                    c
                    for c in top.children
                    if c.type in {"function_declaration", "class_declaration", "lexical_declaration", "variable_declaration"}
                ),
                None,
            )
            if inner is not None:
                stmt = inner

        if stmt.type == "import_statement":
            for ch in stmt.children:
                if ch.type == "string":
                    mod = _node_text(src_bytes, ch).strip("'\"")
                    if mod:
                        imports.append(mod)
                        dependencies.add(mod.split("/")[0] if not mod.startswith(".") else mod)

        elif stmt.type == "function_declaration":
            name_node = stmt.child_by_field_name("name")
            fn_name = _node_text(src_bytes, name_node) or "anonymous"
            functions.append(_function_record(src_bytes, stmt, fn_name, doc_anchor, is_method=False))

        elif stmt.type in {"lexical_declaration", "variable_declaration"}:
            for decl in stmt.children:
                if decl.type != "variable_declarator":
                    continue
                name_node = decl.child_by_field_name("name")
                val_node = decl.child_by_field_name("value")
                var_name = _node_text(src_bytes, name_node)
                if val_node is None:
                    continue
                if val_node.type in {"arrow_function", "function_expression", "function"}:
                    if var_name:
                        functions.append(_function_record(src_bytes, val_node, var_name, doc_anchor, is_method=False))
                elif val_node.type == "call_expression":
                    fn_part = val_node.child_by_field_name("function")
                    if _node_text(src_bytes, fn_part) == "require":
                        args_node = val_node.child_by_field_name("arguments")
                        if args_node:
                            for arg_ch in args_node.children:
                                if arg_ch.type == "string":
                                    mod = _node_text(src_bytes, arg_ch).strip("'\"")
                                    if mod:
                                        imports.append(mod)
                                        dependencies.add(mod.split("/")[0] if not mod.startswith(".") else mod)

        elif stmt.type == "class_declaration":
            name_node = stmt.child_by_field_name("name")
            cls_name = _node_text(src_bytes, name_node) or "AnonymousClass"
            bases: list[str] = []
            methods: list[dict[str, Any]] = []
            attributes: list[str] = []

            for ch in stmt.children:
                if ch.type == "class_heritage":
                    heritage_txt = _node_text(src_bytes, ch)
                    for m in re.findall(r"(?:extends|implements)\s+([A-Za-z0-9_.,\s]+)", heritage_txt):
                        for item in m.split(","):
                            cleaned_b = item.strip().split(" ")[0]
                            if cleaned_b:
                                bases.append(cleaned_b)
                elif ch.type == "class_body":
                    for member in ch.children:
                        if member.type == "method_definition":
                            m_name_node = member.child_by_field_name("name")
                            m_name = _node_text(src_bytes, m_name_node) or "method"
                            methods.append(_function_record(src_bytes, member, m_name, member, is_method=True))
                        elif member.type in {"public_field_definition", "field_definition", "property_declaration"}:
                            f_name_node = member.child_by_field_name("name")
                            if f_name_node:
                                attributes.append(_node_text(src_bytes, f_name_node))

            classes.append(
                {
                    "name": cls_name,
                    "docstring": _preceding_jsdoc(src_bytes, doc_anchor),
                    "bases": bases,
                    "decorators": [],
                    "attributes": sorted(set(attributes)),
                    "methods": methods,
                    "nested_classes": [],
                    "start_line": stmt.start_point[0] + 1,
                    "end_line": stmt.end_point[0] + 1,
                }
            )

    module_doc = None
    if root.children and root.children[0].type == "comment":
        first_raw = _node_text(src_bytes, root.children[0])
        if first_raw.startswith("/**"):
            module_doc = _clean_comment(first_raw) or None

    return {
        "file_path": file_path,
        "module_name": Path(file_path).stem,
        "language": language_label,
        "status": "syntax_error" if has_syntax_error else "success",
        "lines": len(source.splitlines()),
        "module_docstring": module_doc,
        "comments": comments,
        "imports": sorted(set(imports)),
        "dependencies": sorted(dependencies),
        "functions": functions,
        "classes": classes,
        "error": "Erreur de syntaxe JS/TS détectée par tree-sitter" if has_syntax_error else None,
    }


def analyze_js_ts_file(file_path: Path, root_path: Path | None = None) -> dict[str, Any]:
    """Lit un fichier JS/TS sur disque et lance l'analyse statique tree-sitter."""
    rel_path = (
        file_path.relative_to(root_path).as_posix()
        if root_path is not None
        else file_path.as_posix()
    )
    _, label = _get_parser(file_path.suffix)
    try:
        source = file_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return {
            "file_path": rel_path,
            "module_name": file_path.stem,
            "language": label,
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
    return analyze_js_ts_source(source, rel_path)


def extract_js_ts_endpoints(source: str, file_path: str) -> list[dict[str, Any]]:
    """Détecte statiquement les routes Express / Fastify (`app.get('/path', handler)`) via tree-sitter."""
    if not source.strip():
        return []
    parser, language_label = _get_parser(Path(file_path).suffix or ".js")
    src_bytes = source.encode("utf-8", errors="ignore")
    tree = parser.parse(src_bytes)

    endpoints: list[dict[str, Any]] = []
    for node in _collect_all_nodes(tree.root_node):
        if node.type != "call_expression":
            continue
        fn_node = node.child_by_field_name("function")
        args_node = node.child_by_field_name("arguments")
        if fn_node is None or fn_node.type != "member_expression" or args_node is None:
            continue

        prop_node = fn_node.child_by_field_name("property")
        method_name = _node_text(src_bytes, prop_node).lower()
        if method_name not in HTTP_METHODS_JS:
            continue

        arg_values = [ch for ch in args_node.children if ch.type not in {"(", ")", ","}]
        if not arg_values or arg_values[0].type != "string":
            continue

        url_path = _node_text(src_bytes, arg_values[0]).strip("'\"`")
        if not url_path.startswith("/"):
            continue

        handler_name = "anonymous_handler"
        if len(arg_values) >= 2:
            last_arg = arg_values[-1]
            if last_arg.type in {"identifier", "member_expression"}:
                handler_name = _node_text(src_bytes, last_arg)

        path_params = [m.group(1) or m.group(2) for m in EXPRESS_PARAM_RE.finditer(url_path) if (m.group(1) or m.group(2))]

        endpoints.append(
            {
                "file_path": file_path,
                "framework": f"Express/{language_label}",
                "method": method_name.upper(),
                "path": url_path,
                "function_name": handler_name,
                "path_parameters": path_params,
                "query_parameters": [],
                "request_body": "none",
                "response_type": "unknown",
                "docstring": "unknown",
                "line": node.start_point[0] + 1,
            }
        )
    return endpoints
