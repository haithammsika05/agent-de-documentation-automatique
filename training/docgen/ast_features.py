"""Python AST features shared by dataset preparation and inference.

Every source (AST corpus, CodeSearchNet, Code2Doc, DistilKaggle) goes through the same functions, and so does user
code at inference time: the model always sees the same representation.  The flattened AST keeps the node set used
by the Python Code Docstring AST Corpus (``KEEP_NODES``) so the corpus' own ``ast_data`` and ours describe the same
structure; ours is recomputed for every example because the agent recomputes it on user code at inference.
"""

from __future__ import annotations

import ast
import hashlib
import re
import textwrap
from typing import Any

# Node set documented on the dataset card of Mir-2002/python_code_docstring_ast_corpus.
KEEP_NODES = {
    "FunctionDef", "AsyncFunctionDef", "ClassDef", "arguments", "arg", "Return",
    "If", "For", "While", "Try", "With", "Assign", "Call", "Raise", "ExceptHandler", "Compare", "BoolOp",
}
DEF_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


class CodeError(ValueError):
    """Raised when a snippet cannot be turned into a single parsable Python definition."""


# --------------------------------------------------------------------------- normalisation

def normalize_code(code: str) -> str:
    """CRLF -> LF, tabs -> 4 spaces, dedent, strip trailing spaces and runs of blank lines."""
    code = code.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    code = textwrap.dedent(code)
    lines = [ln.rstrip() for ln in code.split("\n")]
    # Extracted methods often lose only the indentation of their first line ("def f(self):\n        body").
    if lines and lines[0] and not lines[0][0].isspace():
        try:
            tree = ast.parse("\n".join(lines))
            node = next((n for n in tree.body if isinstance(n, DEF_NODES)), None)
            shift = node.body[0].col_offset - 4 if node is not None and node.col_offset == 0 else 0
        except (SyntaxError, ValueError, RecursionError):
            shift = 0
        if shift > 0:
            def _ded(ln: str) -> str:
                return ln[min(shift, len(ln) - len(ln.lstrip())):]
            shifted = [lines[0]] + [_ded(ln) for ln in lines[1:]]
            try:
                ast.parse("\n".join(shifted))
                lines = shifted
            except SyntaxError:
                pass
    out: list[str] = []
    for ln in lines:
        if not ln and out and not out[-1]:
            continue
        out.append(ln)
    return "\n".join(out).strip("\n")


def parse(code: str) -> ast.Module:
    try:
        return ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise CodeError(f"unparsable: {type(exc).__name__}") from exc


def main_definition(tree: ast.Module) -> ast.AST:
    """The first function / class definition of the snippet (the documented object)."""
    for node in tree.body:
        if isinstance(node, DEF_NODES):
            return node
    raise CodeError("no function or class definition")


def _docstring_node(node: ast.AST) -> ast.Expr | None:
    body = getattr(node, "body", None)
    if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
            and isinstance(body[0].value.value, str):
        return body[0]
    return None


def extract_docstring(code: str) -> str | None:
    """Docstring of the main definition (None when absent)."""
    tree = parse(code)
    node = main_definition(tree)
    return ast.get_docstring(node, clean=True)


def strip_docstrings(code: str) -> str:
    """Remove every docstring (module, classes, functions) from ``code``; keeps comments and layout otherwise.

    Docstrings would leak the target into the input.  Lines are deleted when the docstring owns its lines; when it
    shares a line with other code, the snippet is regenerated with ``ast.unparse`` (comments are then lost).
    """
    tree = parse(code)
    nodes = [d for n in ast.walk(tree) if isinstance(n, (ast.Module, *DEF_NODES)) for d in [_docstring_node(n)] if d]
    if not nodes:
        return code
    lines = code.split("\n")
    drop: set[int] = set()
    shared = False
    for d in nodes:
        start, end = d.lineno, d.end_lineno or d.lineno
        before = lines[start - 1][: d.col_offset]
        after = lines[end - 1][d.end_col_offset or 0:]
        if before.strip() or after.strip().rstrip(";").strip():
            shared = True
            break
        drop.update(range(start, end + 1))
    if not shared:
        kept = [ln for i, ln in enumerate(lines, 1) if i not in drop]
        candidate = _fill_empty_bodies(normalize_code("\n".join(kept)))
        if _bodies_ok(candidate):
            return candidate
    for d in nodes:  # fallback: rebuild from the tree
        for parent in ast.walk(tree):
            body = getattr(parent, "body", None)
            if isinstance(body, list) and body and body[0] is d:
                parent.body = body[1:] or [ast.Pass()]
    return normalize_code(ast.unparse(tree))


def _bodies_ok(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


def _fill_empty_bodies(code: str) -> str:
    """A function whose body was only a docstring becomes ``pass`` (still parsable)."""
    if _bodies_ok(code):
        return code
    lines = code.split("\n")
    out: list[str] = []
    for i, ln in enumerate(lines):
        out.append(ln)
        if ln.rstrip().endswith(":") and re.match(r"\s*(async\s+def|def|class)\b", ln):
            nxt = next((x for x in lines[i + 1:] if x.strip()), "")
            indent = len(ln) - len(ln.lstrip())
            if not nxt or len(nxt) - len(nxt.lstrip()) <= indent:
                out.append(" " * (indent + 4) + "pass")
    return "\n".join(out)


def canonical_hash(code: str) -> str:
    """Formatting- and comment-insensitive hash used for exact deduplication across sources."""
    try:
        canon = ast.unparse(parse(code))
    except CodeError:
        canon = re.sub(r"\s+", " ", code).strip()
    return hashlib.sha1(canon.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- structure

def _name_of(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _name_of(node.func)
    if isinstance(node, ast.Subscript):
        return _name_of(node.value)
    return ""


def _unparse(node: ast.AST | None, limit: int = 60) -> str | None:
    if node is None:
        return None
    try:
        text = ast.unparse(node)
    except Exception:  # pragma: no cover - exotic nodes
        return None
    text = re.sub(r"\s+", " ", text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[dict[str, Any]]:
    a = fn.args
    positional = list(a.posonlyargs) + list(a.args)
    defaults = [None] * (len(positional) - len(a.defaults)) + list(a.defaults)
    out = []
    for arg, default in zip(positional, defaults):
        out.append({"name": arg.arg, "annotation": _unparse(arg.annotation), "default": _unparse(default)})
    if a.vararg:
        out.append({"name": "*" + a.vararg.arg, "annotation": _unparse(a.vararg.annotation), "default": None})
    for arg, default in zip(a.kwonlyargs, a.kw_defaults):
        out.append({"name": arg.arg, "annotation": _unparse(arg.annotation), "default": _unparse(default)})
    if a.kwarg:
        out.append({"name": "**" + a.kwarg.arg, "annotation": _unparse(a.kwarg.annotation), "default": None})
    return out


def signature(node: ast.AST) -> str:
    """``def name(a: int, b=2) -> str`` / ``class Name(Base)`` (no body)."""
    if isinstance(node, ast.ClassDef):
        bases = [_unparse(b) or "" for b in node.bases]
        return f"class {node.name}" + (f"({', '.join(bases)})" if bases else "")
    parts = []
    for p in _params(node):  # type: ignore[arg-type]
        s = p["name"] + (f": {p['annotation']}" if p["annotation"] else "")
        if p["default"] is not None:
            s += f"={p['default']}" if not p["annotation"] else f" = {p['default']}"
        parts.append(s)
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    ret = _unparse(node.returns)  # type: ignore[attr-defined]
    return f"{prefix} {node.name}({', '.join(parts)})" + (f" -> {ret}" if ret else "")


def _own_nodes(fn: ast.AST):
    """Walk a function body without descending into nested definitions."""
    stack = list(getattr(fn, "body", []))
    while stack:
        n = stack.pop()
        yield n
        if isinstance(n, DEF_NODES):
            continue
        stack.extend(ast.iter_child_nodes(n))


def flatten_ast(node: ast.AST, max_tokens: int = 96) -> str:
    """Pre-order flattening restricted to ``KEEP_NODES`` (same spirit as the corpus' ``ast_data`` field).

    Functions: node types plus ``name:``, ``arg:``, ``return:yes|no``, ``raise:<Exc>`` and ``call:<name>`` tokens.
    Classes: header, ``base:`` tokens and one ``def:<method>`` token per method (bodies are not expanded).
    """
    toks: list[str] = []

    def visit(n: ast.AST, depth: int) -> None:
        if len(toks) >= max_tokens:
            return
        t = type(n).__name__
        if isinstance(n, ast.ClassDef):
            toks.extend([t, f"name:{n.name}"])
            toks.extend(f"base:{_name_of(b)}" for b in n.bases if _name_of(b))
            toks.extend(f"decorator:{_name_of(d)}" for d in n.decorator_list if _name_of(d))
            for child in n.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    toks.append(f"def:{child.name}")
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if depth > 0:  # nested function: header only
                toks.extend([t, f"name:{n.name}"])
                return
            toks.extend([t, f"name:{n.name}"])
            toks.extend(f"decorator:{_name_of(d)}" for d in n.decorator_list if _name_of(d))
            toks.append("arguments")
            toks.extend(f"arg:{p['name'].lstrip('*')}" for p in _params(n))
            for child in n.body:
                visit(child, depth + 1)
            return
        if t in KEEP_NODES:
            if isinstance(n, ast.Return):
                toks.extend(["Return", f"return:{'yes' if n.value is not None else 'no'}"])
            elif isinstance(n, ast.Raise):
                toks.extend(["Raise"] + ([f"raise:{_name_of(n.exc)}"] if n.exc is not None and _name_of(n.exc) else []))
            elif isinstance(n, ast.Call):
                name = _name_of(n.func)
                toks.extend(["Call"] + ([f"call:{name}"] if name else []))
            else:
                toks.append(t)
        for child in ast.iter_child_nodes(n):
            visit(child, depth + (1 if isinstance(child, DEF_NODES) else 0))

    visit(node, 0)
    return " ".join(toks[:max_tokens])


def analyze(code: str, kind_hint: str | None = None, max_ast_tokens: int = 96) -> dict[str, Any]:
    """Structured metadata of the main definition of ``code`` (docstrings must already be stripped)."""
    tree = parse(code)
    node = main_definition(tree)
    if isinstance(node, ast.ClassDef):
        kind = "class"
        init = next((c for c in node.body if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and c.name == "__init__"), None)
        params = [p for p in _params(init) if p["name"] not in ("self", "cls")] if init else []
        own = list(ast.walk(node))
        returns_value = False
        is_generator = False
        methods = [c.name for c in node.body if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef))]
    else:
        raw_params = _params(node)  # type: ignore[arg-type]
        first = raw_params[0]["name"] if raw_params else ""
        kind = kind_hint if kind_hint in ("function", "method") else ("method" if first in ("self", "cls") else "function")
        params = [p for p in raw_params if p["name"] not in ("self", "cls")]
        own = list(_own_nodes(node))
        returns_value = any(isinstance(n, ast.Return) and n.value is not None for n in own)
        is_generator = any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in own)
        methods = []
    raises = sorted({_name_of(n.exc) for n in own if isinstance(n, ast.Raise) and n.exc is not None and _name_of(n.exc)})
    calls: dict[str, int] = {}
    for n in own:
        if isinstance(n, ast.Call):
            nm = _name_of(n.func)
            if nm:
                calls[nm] = calls.get(nm, 0) + 1
    body_stmts = [s for s in getattr(node, "body", []) if not isinstance(s, ast.Pass)]
    trivial = not body_stmts or all(
        isinstance(s, ast.Expr) and isinstance(getattr(s, "value", None), ast.Constant) and s.value.value is Ellipsis
        or isinstance(s, ast.Raise) and _name_of(s.exc) == "NotImplementedError" for s in body_stmts)
    return {
        "kind": kind,
        "name": node.name,
        "signature": signature(node),
        "params": params,
        "returns_annotation": None if isinstance(node, ast.ClassDef) else _unparse(node.returns),  # type: ignore[attr-defined]
        "returns_value": returns_value,
        "is_generator": is_generator,
        "is_async": isinstance(node, ast.AsyncFunctionDef),
        "decorators": [_name_of(d) for d in node.decorator_list if _name_of(d)],
        "bases": [_name_of(b) for b in node.bases if _name_of(b)] if isinstance(node, ast.ClassDef) else [],
        "methods": methods,
        "raises": raises,
        "calls": [k for k, _ in sorted(calls.items(), key=lambda kv: (-kv[1], kv[0]))[:10]],
        "loc": len([ln for ln in code.split("\n") if ln.strip()]),
        "trivial": trivial,
        "ast_flat": flatten_ast(node, max_ast_tokens),
    }


# --------------------------------------------------------------------------- model input

def build_input(meta: dict[str, Any], code: str, use_ast: bool = True, max_ast_words: int | None = None) -> str:
    """Model input text.  Structural fields first (always visible even when the code is truncated), code last.
    ``max_ast_words`` keeps only the first tokens of the flattened AST, leaving room for the code in short inputs."""
    if not use_ast:
        return f"<code> {code}"
    params = " ".join(p["name"] for p in meta.get("params", [])) or "none"
    parts = [
        f"<kind> {meta['kind']}",
        f"<sig> {meta['signature']}",
        f"<params> {params}",
        f"<returns> {'yield' if meta.get('is_generator') else ('yes' if meta.get('returns_value') else 'no')}"
        + (f" {meta['returns_annotation']}" if meta.get("returns_annotation") else ""),
        f"<raises> {' '.join(meta.get('raises') or []) or 'none'}",
        f"<ast> {' '.join(meta['ast_flat'].split()[:max_ast_words]) if max_ast_words else meta['ast_flat']}",
        f"<code> {code}",
    ]
    return "\n".join(parts)
