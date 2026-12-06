"""Render authored specs into Python / JavaScript / TypeScript / Java source code.

``comment`` controls the documentation already present in the generated input:
  none     – no doc comment at all
  summary  – a one-line doc comment
  full     – complete doc comment (params / returns / raises)
  inline   – no doc comment but an inline comment in the body
Drift mutations (wrong documentation on purpose) are produced by ``doc_override``.
"""

from __future__ import annotations

import re
import textwrap

JS_RESERVED = {"default": "defaultValue", "new": "newValue", "delete": "remove"}
JAVA_RESERVED = {"default": "defaultValue", "new": "newValue"}


def snake_to_camel(name: str) -> str:
    parts = name.split("_")
    return parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def ident(name: str, lang: str) -> str:
    if lang == "python":
        return name
    c = snake_to_camel(name)
    reserved = JAVA_RESERVED if lang == "java" else JS_RESERVED
    return reserved.get(c, reserved.get(name, c))


def pascal(name: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in name.split("_"))


def fill(text: str | None, lang: str, names: list[str]) -> str | None:
    """Replace {param} placeholders by the language identifier in backticks."""
    if text is None:
        return None
    def rep(m: re.Match) -> str:
        key = m.group(1)
        return f"`{ident(key, lang)}`" if key in names else m.group(0)
    return re.sub(r"\{(\w+)\}", rep, text)


# ------------------------------------------------------------------ types

def _split_args(inner: str) -> list[str]:
    out, depth, cur = [], 0, ""
    for ch in inner:
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _parse(t: str) -> tuple[str, list[str]]:
    m = re.match(r"^(\w+)\[(.*)\]$", t.strip())
    if m:
        return m.group(1), _split_args(m.group(2))
    return t.strip(), []


def type_py(t: str) -> str:
    head, args = _parse(t)
    if head == "Optional":
        return f"{type_py(args[0])} | None"
    if head == "ordered_map":
        return f"dict[{', '.join(type_py(a) for a in args)}]"
    if args:
        return f"{head}[{', '.join(type_py(a) for a in args)}]"
    return {"callable": "Callable"}.get(head, head)


def type_ts(t: str) -> str:
    head, args = _parse(t)
    prim = {"str": "string", "int": "number", "float": "number", "bool": "boolean", "None": "void",
            "dict": "Record<string, unknown>", "callable": "(payload: Record<string, unknown>) => void"}
    if head == "list" and not args:
        return "unknown[]"
    if head == "list":
        inner = type_ts(args[0])
        return f"({inner})[]" if " " in inner else f"{inner}[]"
    if head == "dict" and args:
        return f"Record<{type_ts(args[0])}, {type_ts(args[1])}>"
    if head == "ordered_map":
        return f"Map<{type_ts(args[0])}, {type_ts(args[1])}>"
    if head == "Optional":
        return f"{type_ts(args[0])} | null"
    return prim.get(head, head)


BOX = {"int": "Integer", "float": "Double", "bool": "Boolean", "str": "String"}


def type_java(t: str, boxed: bool = False) -> str:
    head, args = _parse(t)
    if head == "list":
        return f"List<{type_java(args[0], True)}>" if args else "List<Object>"
    if head == "dict" and args:
        return f"Map<{type_java(args[0], True)}, {type_java(args[1], True)}>"
    if head == "ordered_map":
        return f"LinkedHashMap<{type_java(args[0], True)}, {type_java(args[1], True)}>"
    if head == "Optional":
        return type_java(args[0], True)
    if boxed and head in BOX:
        return BOX[head]
    return {"str": "String", "int": "int", "float": "double", "bool": "boolean", "None": "void",
            "dict": "Map<String, Object>", "callable": "Consumer<Map<String, Object>>"}.get(head, head)


def type_for(t: str, lang: str) -> str | None:
    if lang == "python":
        return type_py(t)
    if lang == "typescript":
        return type_ts(t)
    if lang == "java":
        return type_java(t)
    return None


def default_for(d: str | None, lang: str, t: str = "") -> str | None:
    if d is None:
        return None
    if lang == "python":
        return d
    if d == "{}":
        if lang == "java":
            return "new LinkedHashMap<>()" if t.startswith("ordered_map") else "new HashMap<>()"
        return "new Map()" if t.startswith("ordered_map") else "{}"
    if d == "[]":
        return "new ArrayList<>()" if lang == "java" else "[]"
    return {"True": "true", "False": "false", "None": "null"}.get(d, d)


def jsdoc_type(t: str) -> str:
    return type_ts(t)


# ------------------------------------------------------------------ doc comments

def py_docstring(summary: str, params: list[tuple], returns: tuple, raises: list[tuple], comment: str, indent: str,
                 lang: str = "python", doc_override: str | None = None) -> str:
    names = [p[0] for p in params]
    if doc_override is not None:
        body = doc_override
    elif comment == "summary":
        body = summary
    elif comment == "full":
        lines = [summary]
        if params:
            lines += ["", "Args:"] + [f"    {p[0]} ({type_py(p[1])}): {fill(p[2], lang, names)}" for p in params]
        if returns[0] != "None":
            lines += ["", "Returns:", f"    {type_py(returns[0])}: {fill(returns[1], lang, names)}"]
        if raises:
            lines += ["", "Raises:"] + [f"    {r[0]}: {fill(r[1], lang, names)}" for r in raises]
        body = "\n".join(lines)
    else:
        return ""
    text = '"""' + body + ('\n' if "\n" in body else "") + '"""'
    return textwrap.indent(text, indent) + "\n"


def c_doc(summary: str, params: list[tuple], returns: tuple, raises: list[tuple], comment: str, indent: str, lang: str,
          doc_override: str | None = None) -> str:
    names = [p[0] for p in params]
    if doc_override is not None:
        lines = doc_override.splitlines()
    elif comment == "summary":
        return f"{indent}/** {summary} */\n"
    elif comment == "full":
        lines = [summary]
        for p in params:
            t = "" if lang == "java" else f"{{{jsdoc_type(p[1])}}} "
            lines.append(f"@param {t}{ident(p[0], lang)} {fill(p[2], lang, names)}")
        if returns[0] != "None":
            t = "" if lang == "java" else f"{{{jsdoc_type(returns[0])}}} "
            lines.append(f"@{'return' if lang == 'java' else 'returns'} {t}{fill(returns[1], lang, names)}")
        for r in raises:
            exc = r[0] if lang == "java" else "{" + r[0] + "}"
            lines.append(f"@throws {exc} {fill(r[1], lang, names)}")
    else:
        return ""
    return indent + "/**\n" + "".join(f"{indent} * {ln}".rstrip() + "\n" for ln in lines) + indent + " */\n"


def exc_for(raises: list[tuple], lang: str) -> list[tuple]:
    idx = {"python": 0, "javascript": 1, "typescript": 1, "java": 2}[lang]
    return [(r[0].split("|")[idx], r[1]) for r in raises]


# ------------------------------------------------------------------ functions

def render_function(spec: dict, lang: str, comment: str, doc_override: str | None = None, rename: dict | None = None) -> str:
    """Return a self-contained source file containing the function (Java: inside a utility class)."""
    rename = rename or {}
    impl_lang = "javascript" if lang == "typescript" else lang
    body = spec["impl"][impl_lang]
    params = spec["params"]
    raises = exc_for(spec["raises"], lang)
    name = ident(spec["name"], lang)
    if lang == "python":
        sig_params = []
        for p in params:
            pname = rename.get(p[0], p[0])
            s = f"{pname}: {type_py(p[1])}"
            if p[3] is not None:
                s += f" = {p[3]}"
            sig_params.append(s)
        ret = f" -> {type_py(spec['returns'][0])}"
        doc = py_docstring(spec["summary"], params, spec["returns"], raises, comment, "    ", doc_override=doc_override)
        if rename:
            for old, new in rename.items():
                body = re.sub(rf"\b{old}\b", new, body)
        inline = f"    # {spec['summary'].rstrip('.')}\n" if comment == "inline" else ""
        return f"def {name}({', '.join(sig_params)}){ret}:\n{doc}{inline}{textwrap.indent(body, '    ')}\n"
    if lang in {"javascript", "typescript"}:
        sig_params = []
        for p in params:
            pname = ident(rename.get(p[0], p[0]), lang)
            s = pname + (f": {type_ts(p[1])}" if lang == "typescript" else "")
            d = default_for(p[3], lang, p[1])
            if d is not None:
                s += f" = {d}"
            sig_params.append(s)
        ret = f": {type_ts(spec['returns'][0])}" if lang == "typescript" else ""
        doc = c_doc(spec["summary"], params, spec["returns"], raises, comment, "", lang, doc_override)
        if rename:
            for old, new in rename.items():
                body = re.sub(rf"\b{ident(old, lang)}\b", ident(new, lang), body)
        inline = f"  // {spec['summary'].rstrip('.')}\n" if comment == "inline" else ""
        return f"{doc}export function {name}({', '.join(sig_params)}){ret} {{\n{inline}{textwrap.indent(body, '  ')}\n}}\n"
    # java
    sig_params = [f"{type_java(p[1])} {ident(rename.get(p[0], p[0]), lang)}" for p in params]
    if rename:
        for old, new in rename.items():
            body = re.sub(rf"\b{ident(old, lang)}\b", ident(new, lang), body)
    doc = c_doc(spec["summary"], params, spec["returns"], raises, comment, "    ", lang, doc_override)
    inline = f"        // {spec['summary'].rstrip('.')}\n" if comment == "inline" else ""
    cls = pascal(spec["name"]) + "Util"
    return (f"import java.util.*;\n\npublic final class {cls} {{\n\n    private {cls}() {{\n    }}\n\n"
            f"{doc}    public static {type_java(spec['returns'][0])} {name}({', '.join(sig_params)}) {{\n{inline}"
            f"{textwrap.indent(body, '        ')}\n    }}\n}}\n")


# ------------------------------------------------------------------ classes

def render_class(spec: dict, lang: str, comment: str, method_comment: str) -> str:
    name = spec["name"]
    fields = spec["fields"]
    ctor = spec["ctor"]
    methods = [m for m in spec["methods"] if ("javascript" if lang == "typescript" else lang) in m["impl"]]
    impl_lang = "javascript" if lang == "typescript" else lang
    if lang == "python":
        dataclass = spec.get("style") == "dataclass"
        out = ["from dataclasses import dataclass, field\n\n\n@dataclass" if dataclass else "", f"class {name}:"]
        out = [x for x in out if x]
        doc = py_docstring(spec["summary"], [], ("None", None), [], comment if comment != "full" else "summary", "    ")
        if doc:
            out.append(doc.rstrip("\n"))
            out.append("")
        if dataclass:
            for f in fields:
                d = f[3]
                if d in {"{}", "[]"}:
                    d = f"field(default_factory={'dict' if d == '{}' else 'list'})"
                out.append(f"    {f[0]}: {type_py(f[1])}" + (f" = {d}" if d is not None else ""))
            out.append("")
        else:
            ctor_fields = [f for f in fields if f[0] in ctor]
            params = ", ".join(f"{f[0]}: {type_py(f[1])}" for f in ctor_fields)
            out.append(f"    def __init__(self{', ' + params if params else ''}) -> None:")
            for f in fields:
                if f[0] in ctor:
                    out.append(f"        self.{f[0]} = {f[0]}")
                else:
                    out.append(f"        self.{f[0]}: {type_py(f[1])} = {f[3]}")
            out.append("")
        for m in methods:
            raises = exc_for(m["raises"], lang)
            ps = ", ".join(f"{p[0]}: {type_py(p[1])}" + (f" = {p[3]}" if p[3] is not None else "") for p in m["params"])
            out.append(f"    def {m['name']}(self{', ' + ps if ps else ''}) -> {type_py(m['returns'][0])}:")
            d = py_docstring(m["summary"], m["params"], m["returns"], raises, method_comment, "        ")
            if d:
                out.append(d.rstrip("\n"))
            out.append(textwrap.indent(m["impl"]["python"], "        "))
            out.append("")
        return "\n".join(out).rstrip() + "\n"
    if lang in {"javascript", "typescript"}:
        ts = lang == "typescript"
        out = []
        cdoc = c_doc(spec["summary"], [], ("None", None), [], comment if comment != "full" else "summary", "", lang)
        if cdoc:
            out.append(cdoc.rstrip("\n"))
        out.append(f"export class {name} {{")
        for f in fields:
            fname = ident(f[0], lang)
            d = default_for(f[3], lang, f[1])
            decl = f"  {fname}" + (f": {type_ts(f[1])}" if ts else "") + (f" = {d}" if d is not None else "") + ";"
            out.append(decl)
        ctor_fields = [f for f in fields if f[0] in ctor]
        if ctor_fields:
            ps = ", ".join(ident(f[0], lang) + (f": {type_ts(f[1])}" if ts else "") for f in ctor_fields)
            out += ["", f"  constructor({ps}) {{"] + [f"    this.{ident(f[0], lang)} = {ident(f[0], lang)};" for f in ctor_fields] + ["  }"]
        for m in methods:
            raises = exc_for(m["raises"], lang)
            ps = ", ".join(ident(p[0], lang) + (f": {type_ts(p[1])}" if ts else "") + (f" = {default_for(p[3], lang, p[1])}" if p[3] is not None else "")
                           for p in m["params"])
            ret = f": {type_ts(m['returns'][0])}" if ts else ""
            out.append("")
            d = c_doc(m["summary"], m["params"], m["returns"], raises, method_comment, "  ", lang)
            if d:
                out.append(d.rstrip("\n"))
            out.append(f"  {ident(m['name'], lang)}({ps}){ret} {{")
            out.append(textwrap.indent(m["impl"][impl_lang], "    "))
            out.append("  }")
        out.append("}")
        return "\n".join(out) + "\n"
    # java
    out = ["import java.util.*;", ""]
    if any("callable" in f[1] for f in fields):
        out.insert(1, "import java.util.function.Consumer;")
    cdoc = c_doc(spec["summary"], [], ("None", None), [], comment if comment != "full" else "summary", "", lang)
    if cdoc:
        out.append(cdoc.rstrip("\n"))
    out.append(f"public class {name} {{")
    for f in fields:
        jt = type_java(f[1], boxed=f[1].startswith("Optional"))
        d = default_for(f[3], lang, f[1])
        final = "final " if f[0] in ctor and spec.get("style") == "dataclass" else ""
        out.append(f"    private {final}{jt} {ident(f[0], lang)}" + (f" = {d}" if d is not None and f[0] not in ctor else "") + ";")
    ctor_fields = [f for f in fields if f[0] in ctor]
    out += ["", f"    public {name}({', '.join(type_java(f[1]) + ' ' + ident(f[0], lang) for f in ctor_fields)}) {{"]
    out += [f"        this.{ident(f[0], lang)} = {ident(f[0], lang)};" for f in ctor_fields] + ["    }"]
    for m in methods:
        raises = exc_for(m["raises"], lang)
        ps = ", ".join(f"{type_java(p[1])} {ident(p[0], lang)}" for p in m["params"])
        out.append("")
        d = c_doc(m["summary"], m["params"], m["returns"], raises, method_comment, "    ", lang)
        if d:
            out.append(d.rstrip("\n"))
        rt = type_java(m["returns"][0], boxed=m["returns"][0].startswith("Optional"))
        out.append(f"    public {rt} {ident(m['name'], lang)}({ps}) {{")
        out.append(textwrap.indent(m["impl"]["java"], "        "))
        out.append("    }")
    out.append("}")
    return "\n".join(out) + "\n"
