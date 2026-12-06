"""Python static analysis with the standard ``ast`` module (code is parsed, never imported/executed)."""

from __future__ import annotations

import ast
import io
import tokenize

from app.analyzers.base import ClassInfo, FunctionInfo, ImportInfo, ModuleInfo, Param


def _unparse(node: ast.AST | None) -> str | None:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - defensive
        return None


def _decorator_name(node: ast.expr) -> str:
    return _unparse(node) or "?"


def extract_params(fn: ast.FunctionDef | ast.AsyncFunctionDef, skip_self: bool) -> list[Param]:
    a = fn.args
    params: list[Param] = []
    positional = list(a.posonlyargs) + list(a.args)
    defaults: list[ast.expr | None] = [None] * (len(positional) - len(a.defaults)) + list(a.defaults)
    for i, (arg, default) in enumerate(zip(positional, defaults)):
        if i == 0 and skip_self and arg.arg in {"self", "cls"}:
            continue
        params.append(Param(name=arg.arg, type=_unparse(arg.annotation), default=_unparse(default)))
    if a.vararg:
        params.append(Param(name=a.vararg.arg, type=_unparse(a.vararg.annotation), kind="varargs"))
    for arg, default in zip(a.kwonlyargs, a.kw_defaults):
        params.append(Param(name=arg.arg, type=_unparse(arg.annotation), default=_unparse(default), kind="keyword"))
    if a.kwarg:
        params.append(Param(name=a.kwarg.arg, type=_unparse(a.kwarg.annotation), kind="kwargs"))
    return params


def build_signature(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(fn, ast.AsyncFunctionDef) else "def"
    ret = f" -> {_unparse(fn.returns)}" if fn.returns is not None else ""
    return f"{prefix} {fn.name}({_unparse(fn.args)}){ret}"


class _BodyVisitor(ast.NodeVisitor):
    """Collects raised exceptions and whether a value is returned, without entering nested defs."""

    def __init__(self) -> None:
        self.raises: list[str] = []
        self.returns_value = False
        self.yields = False

    def visit_FunctionDef(self, node):  # noqa: N802 - nested defs are separate units
        return

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_ClassDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef

    def visit_Raise(self, node: ast.Raise) -> None:  # noqa: N802
        exc = node.exc
        if isinstance(exc, ast.Call):
            exc = exc.func
        name = _unparse(exc) if exc is not None else None
        if name and name not in self.raises:
            self.raises.append(name)
        self.generic_visit(node)

    def visit_Return(self, node: ast.Return) -> None:  # noqa: N802
        if node.value is not None and not (isinstance(node.value, ast.Constant) and node.value.value is None):
            self.returns_value = True

    def visit_Yield(self, node):  # noqa: N802
        self.yields = True

    visit_YieldFrom = visit_Yield


def analyze_function(fn: ast.FunctionDef | ast.AsyncFunctionDef, owner: str | None = None) -> FunctionInfo:
    visitor = _BodyVisitor()
    for stmt in fn.body:
        visitor.visit(stmt)
    is_method = owner is not None
    name = fn.name
    return FunctionInfo(
        name=name,
        qualname=f"{owner}.{name}" if owner else name,
        signature=build_signature(fn),
        params=extract_params(fn, skip_self=is_method),
        returns=_unparse(fn.returns),
        docstring=ast.get_docstring(fn),
        decorators=[_decorator_name(d) for d in fn.decorator_list],
        raises=visitor.raises,
        is_async=isinstance(fn, ast.AsyncFunctionDef),
        is_method=is_method,
        returns_value=visitor.returns_value or visitor.yields,
        start_line=fn.lineno,
        end_line=getattr(fn, "end_lineno", fn.lineno) or fn.lineno,
        visibility="private" if name.startswith("_") and not name.startswith("__") else "public",
    )


def analyze_class(node: ast.ClassDef) -> ClassInfo:
    methods: list[FunctionInfo] = []
    attributes: list[Param] = []
    for stmt in node.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods.append(analyze_function(stmt, owner=node.name))
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            attributes.append(Param(name=stmt.target.id, type=_unparse(stmt.annotation), default=_unparse(stmt.value)))
        elif isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if isinstance(t, ast.Name):
                    attributes.append(Param(name=t.id, default=_unparse(stmt.value)))
    init = next((m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name == "__init__"), None)
    if init is not None:
        param_types = {a.arg: _unparse(a.annotation) for a in init.args.args + init.args.kwonlyargs}
        known = {a.name for a in attributes}
        for stmt in ast.walk(init):
            target, value, ann = None, None, None
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
                target, value = stmt.targets[0], stmt.value
            elif isinstance(stmt, ast.AnnAssign):
                target, value, ann = stmt.target, stmt.value, _unparse(stmt.annotation)
            if isinstance(target, ast.Attribute) and _unparse(target.value) == "self" and target.attr not in known:
                if ann is None and isinstance(value, ast.Name):
                    ann = param_types.get(value.id)
                default = None if isinstance(value, ast.Name) and value.id in param_types else _unparse(value)
                attributes.append(Param(name=target.attr, type=ann, default=default))
                known.add(target.attr)
    bases = [_unparse(b) or "?" for b in node.bases]
    kind = "enum" if any(b.split(".")[-1] in {"Enum", "IntEnum", "StrEnum"} for b in bases) else "class"
    return ClassInfo(
        name=node.name,
        bases=bases,
        docstring=ast.get_docstring(node),
        methods=methods,
        attributes=attributes,
        decorators=[_decorator_name(d) for d in node.decorator_list],
        kind=kind,
        start_line=node.lineno,
        end_line=getattr(node, "end_lineno", node.lineno) or node.lineno,
    )


def extract_comments(source: str) -> list[str]:
    comments: list[str] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(source).readline):
            if tok.type == tokenize.COMMENT:
                text = tok.string.lstrip("#").strip()
                if text and not text.startswith("!"):
                    comments.append(text)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    return comments


def module_name_from_path(rel_path: str) -> str:
    parts = rel_path.removesuffix(".py").split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(p for p in parts if p) or rel_path


def analyze_python_source(source: str, rel_path: str = "<memory>.py") -> ModuleInfo:
    info = ModuleInfo(
        path=rel_path,
        module_name=module_name_from_path(rel_path),
        language="python",
        lines=source.count("\n") + (0 if source.endswith("\n") else 1) if source else 0,
    )
    try:
        tree = ast.parse(source, filename=rel_path)
    except SyntaxError as exc:
        info.parse_error = f"SyntaxError line {exc.lineno}: {exc.msg}"
        return info
    info.docstring = ast.get_docstring(tree)
    info.comments = extract_comments(source)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info.functions.append(analyze_function(node))
        elif isinstance(node, ast.ClassDef):
            info.classes.append(analyze_class(node))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                info.imports.append(ImportInfo(module=alias.name, names=[], line=node.lineno))
        elif isinstance(node, ast.ImportFrom):
            mod = ("." * node.level) + (node.module or "")
            info.imports.append(
                ImportInfo(module=mod, names=[a.name for a in node.names], is_relative=node.level > 0, line=node.lineno)
            )
    return info
