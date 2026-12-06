"""JavaScript / TypeScript / Java static analysis based on tree-sitter grammars."""

from __future__ import annotations

import re
from functools import lru_cache

from tree_sitter import Language, Node, Parser

from app.analyzers.base import ClassInfo, FunctionInfo, ImportInfo, ModuleInfo, Param


@lru_cache(maxsize=None)
def get_parser(language: str, tsx: bool = False) -> Parser:
    if language == "javascript":
        import tree_sitter_javascript as m

        lang = Language(m.language())
    elif language == "typescript":
        import tree_sitter_typescript as m

        lang = Language(m.language_tsx() if tsx else m.language_typescript())
    elif language == "java":
        import tree_sitter_java as m

        lang = Language(m.language())
    else:
        raise ValueError(f"Unsupported language: {language}")
    return Parser(lang)


def _t(node: Node | None, src: bytes) -> str:
    if node is None:
        return ""
    return src[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def clean_doc_comment(text: str) -> str | None:
    """Turn a /** ... */ block into plain text (keeps @param/@returns lines)."""
    if not text.startswith("/**"):
        return None
    body = text[3:-2] if text.endswith("*/") else text[3:]
    lines = [re.sub(r"^\s*\*\s?", "", ln).rstrip() for ln in body.splitlines()]
    cleaned = "\n".join(lines).strip()
    return cleaned or None


def _preceding_doc(node: Node, src: bytes) -> str | None:
    target = node
    if node.parent is not None and node.parent.type in {"export_statement"}:
        target = node.parent
    prev = target.prev_named_sibling
    if prev is not None and prev.type in {"comment", "block_comment"} and prev.end_point[0] >= target.start_point[0] - 1:
        return clean_doc_comment(_t(prev, src))
    return None


def _collect_body_facts(body: Node | None, src: bytes, language: str) -> tuple[list[str], bool]:
    raises: list[str] = []
    returns_value = False
    if body is None:
        return raises, returns_value
    stack = [body]
    nested = {"function_declaration", "arrow_function", "function_expression", "method_definition",
              "class_declaration", "lambda_expression", "method_declaration", "class_body"}
    while stack:
        n = stack.pop()
        if n is not body and n.type in nested:
            continue
        if n.type == "throw_statement":
            m = re.search(r"new\s+([A-Za-z_][\w.]*)", _t(n, src))
            name = m.group(1) if m else _t(n, src).removeprefix("throw").strip(" ;")[:40]
            if name and name not in raises:
                raises.append(name)
        elif n.type == "return_statement" and n.named_child_count > 0:
            returns_value = True
        stack.extend(n.children)
    return raises, returns_value


# ---------------------------------------------------------------- JavaScript / TypeScript

def _js_params(params_node: Node | None, src: bytes) -> list[Param]:
    out: list[Param] = []
    if params_node is None:
        return out
    if params_node.type == "identifier":  # arrow fn with single bare param
        return [Param(name=_t(params_node, src))]
    for p in params_node.named_children:
        if p.type == "comment":
            continue
        ptype = None
        default = None
        kind = "positional"
        core = p
        if p.type in {"required_parameter", "optional_parameter"}:
            tnode = p.child_by_field_name("type")
            ptype = _t(tnode, src).lstrip(":").strip() if tnode else None
            val = p.child_by_field_name("value")
            default = _t(val, src) if val else None
            core = p.child_by_field_name("pattern") or p.named_children[0]
            if p.type == "optional_parameter" and default is None:
                default = "undefined"
        if core.type == "assignment_pattern":
            default = _t(core.child_by_field_name("right"), src)
            core = core.child_by_field_name("left") or core
        if core.type == "rest_pattern":
            kind = "varargs"
            name = _t(core, src).lstrip(".")
        else:
            name = _t(core, src)
        out.append(Param(name=name, type=ptype, default=default, kind=kind))
    return out


def _js_function(node: Node, name: str, src: bytes, owner: str | None, doc_node: Node | None = None) -> FunctionInfo:
    params_node = node.child_by_field_name("parameters") or node.child_by_field_name("parameter")
    rtype = node.child_by_field_name("return_type")
    body = node.child_by_field_name("body")
    raises, returns_value = _collect_body_facts(body, src, "js")
    if body is not None and body.type != "statement_block":
        returns_value = True  # concise arrow body returns its expression
    is_async = _t(node, src).lstrip().startswith("async") or any(c.type == "async" for c in node.children)
    params_txt = _t(params_node, src) if params_node is not None else "()"
    if params_node is not None and params_node.type == "identifier":
        params_txt = f"({params_txt})"
    ret_txt = _t(rtype, src).lstrip(":").strip() if rtype else None
    signature = f"{'async ' if is_async else ''}{name}{params_txt}" + (f": {ret_txt}" if ret_txt else "")
    return FunctionInfo(
        name=name,
        qualname=f"{owner}.{name}" if owner else name,
        signature=signature,
        params=_js_params(params_node, src),
        returns=ret_txt,
        docstring=_preceding_doc(doc_node or node, src),
        raises=raises,
        is_async=is_async,
        is_method=owner is not None,
        returns_value=returns_value,
        start_line=node.start_point[0] + 1,
        end_line=node.end_point[0] + 1,
        visibility="private" if name.startswith("#") or name.startswith("_") else "public",
    )


def _js_class(node: Node, src: bytes) -> ClassInfo:
    name = _t(node.child_by_field_name("name"), src)
    bases: list[str] = []
    for c in node.children:
        if c.type == "class_heritage":
            bases = [b.strip() for b in re.split(r"\b(?:extends|implements)\b|,", _t(c, src)) if b.strip()]
    info = ClassInfo(name=name, bases=bases, docstring=_preceding_doc(node, src),
                     start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1)
    body = node.child_by_field_name("body")
    for member in body.named_children if body else []:
        if member.type == "method_definition":
            mname = _t(member.child_by_field_name("name"), src)
            fi = _js_function(member, mname, src, owner=name)
            if any(c.type == "accessibility_modifier" and _t(c, src) == "private" for c in member.children):
                fi.visibility = "private"
            info.methods.append(fi)
        elif member.type in {"public_field_definition", "field_definition"}:
            prop = member.child_by_field_name("name") or member.child_by_field_name("property")
            tnode = member.child_by_field_name("type")
            info.attributes.append(Param(name=_t(prop, src), type=_t(tnode, src).lstrip(":").strip() if tnode else None))
    return info


def _ts_interface(node: Node, src: bytes) -> ClassInfo:
    name = _t(node.child_by_field_name("name"), src)
    info = ClassInfo(name=name, kind="interface", docstring=_preceding_doc(node, src),
                     start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1)
    body = node.child_by_field_name("body")
    for member in body.named_children if body else []:
        if member.type == "property_signature":
            tnode = member.child_by_field_name("type")
            optional = "?" in _t(member, src).split(":")[0]
            info.attributes.append(Param(name=_t(member.child_by_field_name("name"), src),
                                         type=_t(tnode, src).lstrip(":").strip() if tnode else None,
                                         default="undefined" if optional else None))
    return info


def analyze_js_source(source: str, rel_path: str, language: str) -> ModuleInfo:
    src = source.encode("utf-8")
    parser = get_parser(language, tsx=rel_path.endswith(".tsx"))
    tree = parser.parse(src)
    info = ModuleInfo(path=rel_path, module_name=re.sub(r"\.(m|c)?[jt]sx?$", "", rel_path), language=language,
                      lines=source.count("\n") + 1)
    root = tree.root_node
    if root.has_error:
        info.parse_error = "tree-sitter reported syntax errors (partial analysis)"
    first = root.named_children[0] if root.named_child_count else None
    if first is not None and first.type == "comment":
        info.docstring = clean_doc_comment(_t(first, src))

    def handle(node: Node) -> None:
        if node.type == "export_statement":
            for c in node.named_children:
                handle(c)
            return
        if node.type in {"function_declaration", "generator_function_declaration"}:
            info.functions.append(_js_function(node, _t(node.child_by_field_name("name"), src), src, None))
        elif node.type in {"class_declaration", "abstract_class_declaration"}:
            info.classes.append(_js_class(node, src))
        elif node.type == "interface_declaration":
            info.classes.append(_ts_interface(node, src))
        elif node.type in {"lexical_declaration", "variable_declaration"}:
            for decl in node.named_children:
                if decl.type != "variable_declarator":
                    continue
                value = decl.child_by_field_name("value")
                if value is not None and value.type in {"arrow_function", "function_expression", "function"}:
                    info.functions.append(_js_function(value, _t(decl.child_by_field_name("name"), src), src, None, doc_node=node))
        elif node.type == "import_statement":
            srcnode = node.child_by_field_name("source")
            names = re.findall(r"\b([A-Za-z_$][\w$]*)\b", _t(node, src).split("from")[0].replace("import", ""))
            info.imports.append(ImportInfo(module=_t(srcnode, src).strip("'\""), names=[n for n in names if n not in {"as", "type"}],
                                           is_relative=_t(srcnode, src).strip("'\"").startswith("."), line=node.start_point[0] + 1))

    for node in root.named_children:
        handle(node)
    for m in re.finditer(r"require\(\s*['\"]([^'\"]+)['\"]\s*\)", source):
        mod = m.group(1)
        info.imports.append(ImportInfo(module=mod, is_relative=mod.startswith("."), line=source[: m.start()].count("\n") + 1))
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type == "comment":
            text = _t(n, src)
            if not text.startswith("/**"):
                info.comments.append(text.lstrip("/").strip("* \n"))
        stack.extend(n.children)
    return info


# ---------------------------------------------------------------- Java

def _java_modifiers(node: Node, src: bytes) -> tuple[list[str], str]:
    annotations: list[str] = []
    visibility = "package"
    for c in node.children:
        if c.type == "modifiers":
            for m in c.children:
                txt = _t(m, src)
                if m.type in {"marker_annotation", "annotation"}:
                    annotations.append(txt)
                elif txt in {"public", "private", "protected"}:
                    visibility = txt
    return annotations, visibility


def _java_method(node: Node, src: bytes, owner: str) -> FunctionInfo:
    name = _t(node.child_by_field_name("name"), src)
    params_node = node.child_by_field_name("parameters")
    params: list[Param] = []
    for p in params_node.named_children if params_node else []:
        if p.type in {"formal_parameter", "spread_parameter"}:
            pname = p.child_by_field_name("name")
            ptype = p.child_by_field_name("type")
            ann, _ = _java_modifiers(p, src)
            if pname is None:  # spread_parameter
                parts = _t(p, src).split()
                params.append(Param(name=parts[-1], type=" ".join(parts[:-1]), kind="varargs"))
                continue
            params.append(Param(name=_t(pname, src), type=_t(ptype, src),
                                description=" ".join(ann) if ann else None))
    rtype = node.child_by_field_name("type")
    annotations, visibility = _java_modifiers(node, src)
    raises, returns_value = _collect_body_facts(node.child_by_field_name("body"), src, "java")
    for c in node.children:
        if c.type == "throws":
            for t in c.named_children:
                if _t(t, src) not in raises:
                    raises.append(_t(t, src))
    is_ctor = node.type == "constructor_declaration"
    ret = None if is_ctor else _t(rtype, src)
    sig = f"{ret + ' ' if ret else ''}{name}{_t(params_node, src)}"
    return FunctionInfo(name=name, qualname=f"{owner}.{name}", signature=sig, params=params, returns=ret,
                        docstring=_preceding_doc(node, src), decorators=annotations, raises=raises,
                        is_method=True, returns_value=returns_value and ret != "void",
                        start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1,
                        visibility="private" if visibility == "private" else "public")


def _java_type(node: Node, src: bytes) -> ClassInfo:
    name = _t(node.child_by_field_name("name"), src)
    annotations, _ = _java_modifiers(node, src)
    kind = {"interface_declaration": "interface", "enum_declaration": "enum", "record_declaration": "record"}.get(node.type, "class")
    bases: list[str] = []
    sc = node.child_by_field_name("superclass")
    if sc is not None:
        bases.append(_t(sc, src).replace("extends", "").strip())
    for c in node.children:
        if c.type in {"super_interfaces", "extends_interfaces"}:
            bases.extend(x.strip() for x in re.sub(r"^(implements|extends)", "", _t(c, src).strip()).split(",") if x.strip())
    info = ClassInfo(name=name, bases=bases, docstring=_preceding_doc(node, src), decorators=annotations, kind=kind,
                     start_line=node.start_point[0] + 1, end_line=node.end_point[0] + 1)
    if node.type == "record_declaration":
        params = node.child_by_field_name("parameters")
        for p in params.named_children if params else []:
            if p.type == "formal_parameter":
                info.attributes.append(Param(name=_t(p.child_by_field_name("name"), src), type=_t(p.child_by_field_name("type"), src)))
    body = node.child_by_field_name("body")
    for member in body.named_children if body else []:
        if member.type in {"method_declaration", "constructor_declaration"}:
            info.methods.append(_java_method(member, src, name))
        elif member.type == "field_declaration":
            ftype = _t(member.child_by_field_name("type"), src)
            for d in member.named_children:
                if d.type == "variable_declarator":
                    val = d.child_by_field_name("value")
                    info.attributes.append(Param(name=_t(d.child_by_field_name("name"), src), type=ftype,
                                                 default=_t(val, src) if val else None))
        elif member.type == "enum_body_declarations":
            for sub in member.named_children:
                if sub.type in {"method_declaration", "constructor_declaration"}:
                    info.methods.append(_java_method(sub, src, name))
        elif member.type == "enum_constant":
            info.attributes.append(Param(name=_t(member.child_by_field_name("name"), src), type=name))
    return info


def analyze_java_source(source: str, rel_path: str) -> ModuleInfo:
    src = source.encode("utf-8")
    tree = get_parser("java").parse(src)
    root = tree.root_node
    info = ModuleInfo(path=rel_path, module_name=rel_path.removesuffix(".java").replace("/", "."), language="java",
                      lines=source.count("\n") + 1)
    if root.has_error:
        info.parse_error = "tree-sitter reported syntax errors (partial analysis)"
    for node in root.named_children:
        if node.type == "package_declaration":
            pkg = _t(node, src).replace("package", "").strip(" ;")
            info.module_name = f"{pkg}.{rel_path.rsplit('/', 1)[-1].removesuffix('.java')}"
        elif node.type == "import_declaration":
            mod = _t(node, src).replace("import", "").replace("static", "").strip(" ;")
            info.imports.append(ImportInfo(module=mod, names=[mod.rsplit(".", 1)[-1]], line=node.start_point[0] + 1))
        elif node.type in {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"}:
            info.classes.append(_java_type(node, src))
    stack = [root]
    while stack:
        n = stack.pop()
        if n.type in {"line_comment", "block_comment"} and not _t(n, src).startswith("/**"):
            info.comments.append(_t(n, src).lstrip("/").strip("* \n"))
        stack.extend(n.children)
    return info
