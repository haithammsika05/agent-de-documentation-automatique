"""DriftDetector: compares source code (static analysis = truth) with its documentation."""

from __future__ import annotations

import json
import re
from typing import Any

import yaml

from app.generators.docstrings import parse_docstring

SEVERITY_WEIGHT = {"high": 6, "medium": 3, "low": 1}
ENDPOINT_RE = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+`?(/[\w\-./{}:<>]*)`?")


def norm_type(t: str | None) -> str:
    if not t:
        return ""
    t = t.strip().strip("`").replace(" ", "")
    t = re.sub(r"^Optional\[(.*)\]$", r"\1|None", t)
    t = t.replace("typing.", "").replace("List[", "list[").replace("Dict[", "dict[").replace("Tuple[", "tuple[")
    aliases = {"integer": "int", "string": "str", "boolean": "bool", "Integer": "int", "Long": "long", "String": "string"}
    return aliases.get(t, t).lower()


def norm_path(p: str) -> str:
    p = re.sub(r"{[^}]+}|:\w+|<[^>]+>", "{}", p.strip().rstrip("/") or "/")
    return p.lower()


def _issue(kind: str, severity: str, file: str, line: int, element: str, message: str,
           expected: str | None = None, found: str | None = None, suggestion: str | None = None) -> dict[str, Any]:
    return {"type": kind, "severity": severity, "file": file, "line": line, "element": element, "message": message,
            "expected": expected, "found": found, "suggestion": suggestion}


def suggest_docstring(fn: dict, language: str) -> str:
    """Corrected doc comment skeleton: keeps existing descriptions, never invents behaviour."""
    parsed = parse_docstring(fn.get("docstring"))
    summary = parsed.summary or "TODO: describe what this function does."
    params = fn.get("params", [])
    if language == "python":
        lines = ['"""' + summary, ""]
        if params:
            lines.append("Args:")
            for p in params:
                t = f" ({p['type']})" if p.get("type") else ""
                lines.append(f"    {p['name']}{t}: {parsed.params.get(p['name']) or 'TODO: describe.'}")
        if fn.get("returns") or fn.get("returns_value"):
            lines += ["", "Returns:", f"    {fn.get('returns') or 'TODO: type'}: {parsed.returns or 'TODO: describe.'}"]
        if fn.get("raises"):
            lines += ["", "Raises:"] + [f"    {r}: {parsed.raises.get(r) or 'TODO: describe when.'}" for r in fn["raises"]]
        return "\n".join(lines) + '\n"""'
    lines = ["/**", f" * {summary}"]
    for p in params:
        t = "" if language == "java" else f"{{{p.get('type') or '*'}}} "
        lines.append(f" * @param {t}{p['name']} {parsed.params.get(p['name']) or 'TODO: describe.'}")
    if fn.get("returns_value") or (fn.get("returns") not in (None, "void")):
        t = "" if language == "java" else f"{{{fn.get('returns') or '*'}}} "
        lines.append(f" * @returns {t}{parsed.returns or 'TODO: describe.'}".replace("@returns", "@return" if language == "java" else "@returns"))
    for r in fn.get("raises", []):
        lines.append(f" * @throws {r} {parsed.raises.get(r) or 'TODO: describe when.'}")
    return "\n".join(lines) + "\n */"


def detect_function_drift(fn: dict, language: str, file: str = "<memory>", owner_kind: str = "function") -> list[dict]:
    issues: list[dict] = []
    name = fn.get("qualname") or fn["name"]
    line = fn.get("start_line", 1)
    doc = fn.get("docstring")
    if fn.get("visibility") == "private" or fn["name"].startswith("__"):
        return issues
    if not doc:
        issues.append(_issue("undocumented_function", "medium" if not fn.get("is_method") else "low", file, line, name,
                             f"Public {owner_kind} `{name}` has no documentation.", suggestion=suggest_docstring(fn, language)))
        return issues
    parsed = parse_docstring(doc)
    code_params = {p["name"]: p for p in fn.get("params", [])}
    documents_params = bool(parsed.params) or parsed.style in {"google", "numpy", "sphinx", "jsdoc"} and bool(re.search(r"Args:|Parameters|:param|@param", doc))
    if documents_params:
        for pname in parsed.params:
            if pname not in code_params:
                issues.append(_issue("obsolete_parameter", "high", file, line, f"{name}({pname})",
                                     f"Documentation describes parameter `{pname}` which does not exist in the signature.",
                                     expected=", ".join(code_params) or "(no parameters)", found=pname,
                                     suggestion=suggest_docstring(fn, language)))
        for pname, p in code_params.items():
            if pname not in parsed.params and p.get("kind") not in {"kwargs"}:
                issues.append(_issue("missing_parameter", "medium", file, line, f"{name}({pname})",
                                     f"Parameter `{pname}` is not documented.", expected=pname,
                                     suggestion=suggest_docstring(fn, language)))
        for pname, dtype in parsed.param_types.items():
            ctype = code_params.get(pname, {}).get("type")
            if ctype and dtype and norm_type(ctype) != norm_type(dtype) and dtype != "*":
                issues.append(_issue("type_mismatch", "high", file, line, f"{name}({pname})",
                                     f"Documented type of `{pname}` is `{dtype}` but the code declares `{ctype}`.",
                                     expected=ctype, found=dtype, suggestion=suggest_docstring(fn, language)))
    declared = fn.get("returns")
    if parsed.return_type and declared and norm_type(parsed.return_type) != norm_type(declared):
        issues.append(_issue("return_mismatch", "high", file, line, name,
                             f"Documented return type `{parsed.return_type}` differs from the declared `{declared}`.",
                             expected=declared, found=parsed.return_type, suggestion=suggest_docstring(fn, language)))
    elif (parsed.returns or parsed.return_type) and not fn.get("returns_value") and declared in (None, "None", "void"):
        issues.append(_issue("return_mismatch", "medium", file, line, name,
                             "Documentation describes a return value but the code never returns one.",
                             expected=declared or "None", found=parsed.return_type or parsed.returns,
                             suggestion=suggest_docstring(fn, language)))
    return issues


def detect_module_drift(module: dict) -> list[dict]:
    issues: list[dict] = []
    lang, path = module["language"], module["path"]
    for fn in module.get("functions", []):
        issues += detect_function_drift(fn, lang, path)
    for cls in module.get("classes", []):
        if not cls.get("docstring") and cls.get("kind") != "interface":
            issues.append(_issue("undocumented_class", "medium", path, cls.get("start_line", 1), cls["name"],
                                 f"Class `{cls['name']}` has no documentation."))
        for m in cls.get("methods", []):
            issues += detect_function_drift(m, lang, path, owner_kind="method")
    return issues


def documented_endpoints(text: str) -> set[tuple[str, str]]:
    return {(m.group(1), norm_path(m.group(2))) for m in ENDPOINT_RE.finditer(text)}


def openapi_endpoints(text: str) -> set[tuple[str, str]]:
    try:
        spec = json.loads(text) if text.lstrip().startswith("{") else yaml.safe_load(text)
    except Exception:
        return set()
    out = set()
    for path, ops in (spec or {}).get("paths", {}).items():
        for method in ops or {}:
            if method.lower() in {"get", "post", "put", "patch", "delete"}:
                out.add((method.upper(), norm_path(path)))
    return out


def detect_endpoint_doc_drift(endpoints: list[dict], doc_text: str, doc_file: str, kind: str = "readme") -> list[dict]:
    """Compare endpoints in code with endpoints mentioned in a README (or an OpenAPI file)."""
    issues: list[dict] = []
    documented = openapi_endpoints(doc_text) if kind == "openapi" else documented_endpoints(doc_text)
    if not documented and kind == "readme":
        return issues
    code = {(e["method"], norm_path(e["path"])): e for e in endpoints if e["method"] != "ANY"}
    code_paths = {p: m for (m, p) in code}
    for (method, path) in sorted(documented - set(code)):
        if path in code_paths:
            actual = sorted(m for (m, p) in code if p == path)
            if method not in actual:
                issues.append(_issue("http_method_mismatch", "high", doc_file, 1, f"{method} {path}",
                                     f"`{doc_file}` documents `{method} {path}` but the code exposes {', '.join(actual)} on this path.",
                                     expected=", ".join(actual), found=method,
                                     suggestion=f"Replace `{method} {path}` with `{actual[0]} {path}`."))
            continue
        issues.append(_issue("removed_endpoint", "high", doc_file, 1, f"{method} {path}",
                             f"`{doc_file}` documents `{method} {path}` which no longer exists in the code.",
                             found=f"{method} {path}", suggestion=f"Remove `{method} {path}` from {doc_file}."))
    documented_paths = {p for (_, p) in documented}
    for (method, path), ep in sorted(code.items()):
        if (method, path) not in documented and path not in documented_paths:
            issues.append(_issue("missing_endpoint", "medium", doc_file, 1, f"{method} {ep['path']}",
                                 f"Endpoint `{method} {ep['path']}` ({ep['file']}:{ep['line']}) is not documented in `{doc_file}`.",
                                 expected=f"{method} {ep['path']}",
                                 suggestion=f"- `{method} {ep['path']}` — handled by `{ep['handler']}`"))
    return issues


def detect_readme_references(readme: str, analysis: dict, doc_file: str) -> list[dict]:
    """README mentions files or symbols (in backticks) that no longer exist → outdated README."""
    issues: list[dict] = []
    files = {f["path"] for f in analysis.get("files", [])}
    symbols = set()
    for m in analysis.get("modules", []):
        symbols |= {f["name"] for f in m["functions"]} | {c["name"] for c in m["classes"]}
        symbols |= {meth["name"] for c in m["classes"] for meth in c["methods"]}
    for ref in sorted(set(re.findall(r"`([\w./-]+\.(?:py|js|ts|java))`", readme))):
        if ref not in files and not any(f.endswith("/" + ref) for f in files):
            issues.append(_issue("outdated_readme", "medium", doc_file, 1, ref, f"`{doc_file}` references file `{ref}` which does not exist.",
                                 found=ref, suggestion=f"Remove or update the reference to `{ref}`."))
    for ref in sorted(set(re.findall(r"`(\w+)\(\)`", readme))):
        if ref not in symbols:
            issues.append(_issue("outdated_readme", "medium", doc_file, 1, f"{ref}()", f"`{doc_file}` mentions `{ref}()` which is not defined in the code.",
                                 found=ref, suggestion=f"Remove or update the reference to `{ref}()`."))
    return issues


def detect_snapshot_changes(previous: dict | None, current: dict) -> list[dict]:
    """Changes between two analyses (watcher / re-analysis): modified parameters, deleted endpoints."""
    if not previous:
        return []
    issues: list[dict] = []

    def fn_index(a: dict) -> dict[str, tuple[dict, str]]:
        out = {}
        for m in a.get("modules", []):
            for f in m["functions"]:
                out[f"{m['path']}::{f['qualname']}"] = (f, m["path"])
            for c in m["classes"]:
                for f in c["methods"]:
                    out[f"{m['path']}::{f['qualname']}"] = (f, m["path"])
        return out

    old, new = fn_index(previous), fn_index(current)
    for key, (f, path) in new.items():
        if key in old:
            before = [(p["name"], p.get("type")) for p in old[key][0]["params"]]
            after = [(p["name"], p.get("type")) for p in f["params"]]
            if before != after:
                issues.append(_issue("parameter_changed", "high", path, f.get("start_line", 1), f["qualname"],
                                     f"Signature of `{f['qualname']}` changed: documentation must be updated.",
                                     expected=f["signature"], found=old[key][0]["signature"], suggestion=suggest_docstring(f, "python" if path.endswith(".py") else "javascript")))
    old_eps = {(e["method"], e["path"]) for e in previous.get("endpoints", [])}
    new_eps = {(e["method"], e["path"]) for e in current.get("endpoints", [])}
    for method, path in sorted(old_eps - new_eps):
        issues.append(_issue("endpoint_deleted", "high", "-", 1, f"{method} {path}",
                             f"Endpoint `{method} {path}` was removed from the code since the previous analysis.",
                             found=f"{method} {path}", suggestion="Remove it from README / OpenAPI documentation."))
    return issues


def run_drift_detection(analysis: dict, previous: dict | None = None) -> dict[str, Any]:
    issues: list[dict] = []
    for m in analysis.get("modules", []):
        issues += detect_module_drift(m)
    readmes = {k: v for k, v in analysis.get("existing_docs", {}).items() if k.rsplit("/", 1)[-1].lower() == "readme.md"}
    endpoints = analysis.get("endpoints", [])
    for rel, text in readmes.items():
        issues += detect_endpoint_doc_drift(endpoints, text, rel, "readme")
        issues += detect_readme_references(text, analysis, rel)
    if endpoints and not any(documented_endpoints(t) for t in readmes.values()) and not analysis.get("existing_openapi"):
        issues.append(_issue("missing_endpoint", "medium", "README.md", 1, "API",
                             f"{len(endpoints)} endpoint(s) exist in the code but no README/OpenAPI documents them.",
                             suggestion="Generate README.md and openapi.yaml with DocuAgent."))
    for rel, text in analysis.get("existing_openapi", {}).items():
        issues += detect_endpoint_doc_drift(endpoints, text, rel, "openapi")
    issues += detect_snapshot_changes(previous, analysis)
    for i, issue in enumerate(issues, 1):
        issue["id"] = i
    penalty = sum(SEVERITY_WEIGHT[i["severity"]] for i in issues)
    n_items = max(1, analysis.get("summary", {}).get("functions", 0) + analysis.get("summary", {}).get("classes", 0) + len(endpoints))
    score = max(0.0, round(100.0 - 100.0 * penalty / (n_items * 6), 1))
    by_type: dict[str, int] = {}
    for i in issues:
        by_type[i["type"]] = by_type.get(i["type"], 0) + 1
    return {"issues": issues, "score": score, "by_type": by_type, "total": len(issues)}
