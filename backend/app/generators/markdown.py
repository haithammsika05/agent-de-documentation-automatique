"""Canonical DocuAgent Markdown format for functions, classes, modules and endpoints.

The same renderers are used by the application, by the dataset generator (reference outputs)
and by the evaluation (parsers below turn Markdown back into structured facts).
Facts that cannot be derived from the code are written as ``unknown`` / NOT_DOCUMENTED.
"""

from __future__ import annotations

import re
from typing import Any

from app.generators.docstrings import parse_docstring

UNKNOWN = "unknown"
NOT_DOCUMENTED = "Not documented in the source code."
NO_SUMMARY = "No description is available in the source code."


def _cell(text: str | None) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def _p(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def resolve_return_type(fn: dict, language: str, doc_type: str | None = None) -> str:
    rtype = _p(fn, "returns")
    if rtype:
        return rtype
    if doc_type:
        return doc_type
    if language == "python":
        return "None" if not _p(fn, "returns_value") else UNKNOWN
    if language in {"javascript", "typescript"}:
        return "void" if not _p(fn, "returns_value") else UNKNOWN
    return UNKNOWN


def function_facts(fn: dict, language: str) -> dict[str, Any]:
    """Structured facts used both to render docs and to evaluate them."""
    parsed = parse_docstring(_p(fn, "docstring"))
    params = []
    for p in _p(fn, "params", []):
        name = _p(p, "name")
        params.append({
            "name": name,
            "type": _p(p, "type") or parsed.param_types.get(name) or UNKNOWN,
            "required": _p(p, "default") is None and _p(p, "kind") not in {"varargs", "kwargs"},
            "default": _p(p, "default"),
            "kind": _p(p, "kind", "positional"),
        })
    return {
        "name": _p(fn, "name"),
        "params": params,
        "returns": resolve_return_type(fn, language, parsed.return_type),
        "raises": list(_p(fn, "raises", []) or []),
    }


def render_function_doc(
    fn: dict,
    language: str,
    summary: str | None = None,
    param_descriptions: dict[str, str] | None = None,
    return_description: str | None = None,
    raise_descriptions: dict[str, str] | None = None,
    heading_level: int = 2,
) -> str:
    parsed = parse_docstring(_p(fn, "docstring"))
    facts = function_facts(fn, language)
    pdesc = {**parsed.params, **(param_descriptions or {})}
    rdesc = {**parsed.raises, **(raise_descriptions or {})}
    h = "#" * heading_level
    out = [f"{h} `{_p(fn, 'qualname') or _p(fn, 'name')}`", "", f"**Signature:** `{_p(fn, 'signature')}`", ""]
    out += [summary or parsed.summary or NO_SUMMARY, ""]
    out += [f"{h}# Parameters", ""]
    if facts["params"]:
        out += ["| Name | Type | Required | Default | Description |", "|------|------|----------|---------|-------------|"]
        for p in facts["params"]:
            name = p["name"]
            display = f"*{name}" if p["kind"] == "varargs" else f"**{name}" if p["kind"] == "kwargs" else name
            out.append(
                f"| `{display}` | `{_cell(p['type'])}` | {'yes' if p['required'] else 'no'} | "
                f"{'`' + _cell(p['default']) + '`' if p['default'] is not None else '—'} | {_cell(pdesc.get(name)) or NOT_DOCUMENTED} |"
            )
    else:
        out.append("_No parameters._")
    out += ["", f"{h}# Returns", ""]
    is_ctor = language == "java" and _p(fn, "returns") is None and _p(fn, "is_method")
    if is_ctor:
        out.append("_Constructor (no return value)._")
    else:
        rtype = facts["returns"]
        desc = return_description or parsed.returns
        if rtype in {"None", "void"} and not desc:
            out.append(f"`{rtype}` — the function does not return a value.")
        else:
            out.append(f"`{_cell(rtype)}` — {_cell(desc) or NOT_DOCUMENTED}")
    if facts["raises"]:
        out += ["", f"{h}# Raises", ""]
        for exc in facts["raises"]:
            out.append(f"- `{exc}` — {_cell(rdesc.get(exc)) or NOT_DOCUMENTED}")
    return "\n".join(out).rstrip() + "\n"


def render_class_doc(cls: dict, language: str, summary: str | None = None, method_summaries: dict[str, str] | None = None,
                     heading_level: int = 2) -> str:
    h = "#" * heading_level
    kind = _p(cls, "kind", "class")
    parsed = parse_docstring(_p(cls, "docstring"))
    out = [f"{h} {kind.capitalize()} `{_p(cls, 'name')}`", ""]
    bases = _p(cls, "bases", [])
    if bases:
        out += [f"**Inherits from:** {', '.join(f'`{b}`' for b in bases)}", ""]
    decorators = _p(cls, "decorators", [])
    if decorators:
        out += [f"**Decorators / annotations:** {', '.join(f'`{d}`' for d in decorators)}", ""]
    out += [summary or parsed.summary or NO_SUMMARY, ""]
    attrs = _p(cls, "attributes", [])
    out += [f"{h}# Attributes", ""]
    if attrs:
        out += ["| Name | Type | Default |", "|------|------|---------|"]
        for a in attrs:
            d = _p(a, "default")
            out.append(f"| `{_p(a, 'name')}` | `{_cell(_p(a, 'type') or UNKNOWN)}` | {'`' + _cell(d) + '`' if d is not None else '—'} |")
    else:
        out.append("_No attributes declared at class level._")
    methods = _p(cls, "methods", [])
    out += ["", f"{h}# Methods", ""]
    if methods:
        out += ["| Method | Signature | Description |", "|--------|-----------|-------------|"]
        for m in methods:
            ms = (method_summaries or {}).get(_p(m, "name")) or parse_docstring(_p(m, "docstring")).summary or NOT_DOCUMENTED
            out.append(f"| `{_p(m, 'name')}` | `{_cell(_p(m, 'signature'))}` | {_cell(ms)} |")
    else:
        out.append("_No methods._")
    return "\n".join(out).rstrip() + "\n"


def _names(items: list) -> str:
    return ", ".join(f"`{_p(i, 'name')}`" for i in items) or "none"


def render_module_doc(module: dict, summary: str | None = None, include_details: bool = True) -> str:
    language = _p(module, "language")
    out = [f"# Module `{_p(module, 'path')}`", "", f"**Language:** {language} · **Lines:** {_p(module, 'lines')}", ""]
    out += [summary or parse_docstring(_p(module, "docstring")).summary or NO_SUMMARY, ""]
    imports = _p(module, "imports", [])
    out += ["## Imports", ""]
    if imports:
        for imp in imports:
            names = _p(imp, "names") or []
            out.append(f"- `{_p(imp, 'module')}`" + (f" ({', '.join(names)})" if names else ""))
    else:
        out.append("_No imports._")
    classes = _p(module, "classes", [])
    functions = _p(module, "functions", [])
    out += ["", "## Contents", "", f"- Classes: {_names(classes)}", f"- Functions: {_names(functions)}", ""]
    if include_details:
        for c in classes:
            out += [render_class_doc(c, language, heading_level=2), ""]
        for f in functions:
            out += [render_function_doc(f, language, heading_level=2), ""]
    return "\n".join(out).rstrip() + "\n"


def endpoint_title(ep: dict) -> str:
    return f"{_p(ep, 'method')} {_p(ep, 'path')}"


def render_endpoint_doc(ep: dict, summary: str | None = None, heading_level: int = 2) -> str:
    h = "#" * heading_level
    out = [f"{h} `{endpoint_title(ep)}`", "",
           f"**Handler:** `{_p(ep, 'handler')}` · **Framework:** {_p(ep, 'framework')} · **Source:** `{_p(ep, 'file')}:{_p(ep, 'line')}`", ""]
    if _p(ep, "method") == "ANY":
        out += ["> The HTTP method is not restricted in the source code (the view accepts any method).", ""]
    out += [summary or (parse_docstring(_p(ep, "summary")).summary if _p(ep, "summary") else "") or NO_SUMMARY, ""]
    for title, key in (("Path parameters", "path_params"), ("Query parameters", "query_params")):
        out += [f"{h}# {title}", ""]
        items = _p(ep, key, [])
        if items:
            out += ["| Name | Type | Required | Default |", "|------|------|----------|---------|"]
            for p in items:
                d = _p(p, "default")
                req = "yes" if key == "path_params" or d is None else "no"
                out.append(f"| `{_p(p, 'name')}` | `{_cell(_p(p, 'type') or UNKNOWN)}` | {req} | {'`' + _cell(d) + '`' if d is not None and key != 'path_params' else '—'} |")
        else:
            out.append("_None._")
        out.append("")
    out += [f"{h}# Request body", "", f"`{_cell(_p(ep, 'body'))}`" if _p(ep, "body") else "_None._", ""]
    out += [f"{h}# Responses", "", "| Status | Description |", "|--------|-------------|"]
    for r in _p(ep, "responses", []):
        schema = _p(r, "schema")
        out.append(f"| {_p(r, 'status')} | {_cell(_p(r, 'description'))}{' (`' + _cell(schema) + '`)' if schema else ''} |")
    return "\n".join(out).rstrip() + "\n"


# ------------------------------------------------------------------ parsers (evaluation)

def _table_after(md: str, heading: str) -> list[list[str]]:
    m = re.search(rf"^#+\s*{re.escape(heading)}\s*$(.*?)(?=^#+\s|\Z)", md, re.M | re.S | re.I)
    if not m:
        return []
    rows = []
    for ln in m.group(1).splitlines():
        ln = ln.strip()
        if not ln.startswith("|") or re.match(r"^\|[\s\-|:]+\|$", ln):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", ln.strip("|"))]
        rows.append(cells)
    return rows[1:] if rows else []


def _strip_code(s: str) -> str:
    return s.strip().strip("`").strip()


def parse_function_doc(md: str) -> dict[str, Any]:
    name = re.search(r"^#+\s*`([^`]+)`", md, re.M)
    params = [{"name": _strip_code(r[0]).lstrip("*"), "type": _strip_code(r[1]) if len(r) > 1 else UNKNOWN}
              for r in _table_after(md, "Parameters") if r]
    ret = re.search(r"^#+\s*Returns\s*$\s*`([^`]*)`", md, re.M)
    rblock = re.search(r"^#+\s*Raises\s*$(.*?)(?=^#+\s|\Z)", md, re.M | re.S)
    raises = re.findall(r"^- `([^`]+)`", rblock.group(1), re.M) if rblock else []
    return {"name": name.group(1).split(".")[-1] if name else None, "params": params,
            "returns": ret.group(1) if ret else None, "raises": raises}


def parse_endpoint_doc(md: str) -> dict[str, Any]:
    title = re.search(r"^#+\s*`([A-Z]+)\s+([^`]+)`", md, re.M)
    statuses = [r[0].strip() for r in _table_after(md, "Responses") if r and re.match(r"^\d{3}$", r[0].strip())]
    return {
        "method": title.group(1) if title else None,
        "path": title.group(2).strip() if title else None,
        "path_params": [_strip_code(r[0]) for r in _table_after(md, "Path parameters") if r],
        "query_params": [_strip_code(r[0]) for r in _table_after(md, "Query parameters") if r],
        "statuses": statuses,
    }


def parse_class_doc(md: str) -> dict[str, Any]:
    name = re.search(r"^#+\s*\w+\s+`([^`]+)`", md, re.M)
    return {
        "name": name.group(1) if name else None,
        "methods": [_strip_code(r[0]) for r in _table_after(md, "Methods") if r],
        "attributes": [_strip_code(r[0]) for r in _table_after(md, "Attributes") if r],
    }


def has_valid_markdown_structure(md: str) -> bool:
    """Minimal format check: a heading, no unbalanced code fences, well-formed tables."""
    if not re.search(r"^#{1,6}\s+\S", md, re.M):
        return False
    if md.count("```") % 2:
        return False
    for block in re.findall(r"((?:^\|.*\|\s*$\n?)+)", md, re.M):
        rows = [r for r in block.strip().splitlines()]
        widths = {len(re.split(r"(?<!\\)\|", r.strip().strip("|"))) for r in rows}
        if len(widths) > 1:
            return False
    return True
