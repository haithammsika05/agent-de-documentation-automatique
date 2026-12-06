"""Step 4 — Validate every example against an independent re-analysis of its input.

The input code is re-parsed with the DocuAgent static analyzers (the code is never executed) and the facts
stated in the output are compared with what the code really contains:

* function_documentation — name, parameter names (in order), parameter types, return type, raised exceptions;
* class_documentation    — class name, every documented method exists, every public method is documented;
* module_documentation   — documented functions/classes exist and the contents list matches the module;
* api_documentation      — method, path, path/query parameters and status codes of every endpoint;
* readme_generation      — overview metrics, module table and endpoint table match the re-analysed project;
* architecture_explanation — module count and layer membership match the re-computed architecture;
* drift_detection        — JSON is valid, issue types are known, and re-running the detector gives the same types.

Every Markdown output is also checked for structure (headings, balanced fences, regular tables) and for
hallucinated identifiers (a documented symbol that does not appear in the input).

Rows that pass get ``verified: true`` plus a ``validation`` record.  Rows that fail are written with their
reasons to processed/validation_rejected.jsonl — they are never silently fixed.

processed/deduplicated.jsonl → processed/validated.jsonl, processed/validation_rejected.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from dataset.scripts.common import (ALLOWED_LICENSES, DIFFICULTIES, LANGUAGES, PROCESSED, REQUIRED, SOURCES, TASK_TYPES,
                                    read_jsonl, write_json, write_jsonl)

from app.analyzers.engine import CodeAnalyzer, analyze_source, endpoints_for_sources  # noqa: E402
from app.generators.architecture import build_architecture  # noqa: E402
from app.generators.markdown import (function_facts, has_valid_markdown_structure, parse_class_doc,  # noqa: E402
                                     parse_endpoint_doc, parse_function_doc)
from app.services.drift_detector import (detect_endpoint_doc_drift, detect_function_drift,  # noqa: E402
                                         detect_readme_references, norm_type)

DRIFT_TYPES = {"undocumented_function", "undocumented_class", "obsolete_parameter", "missing_parameter", "type_mismatch",
               "return_mismatch", "removed_endpoint", "missing_endpoint", "http_method_mismatch", "outdated_readme",
               "parameter_changed", "endpoint_deleted"}
EXT = {"python": "py", "javascript": "js", "typescript": "ts", "java": "java"}
CONSTRUCTORS = {"__init__", "constructor"}


# ------------------------------------------------------------------ helpers

def all_functions(module) -> list[dict]:
    fns = [asdict(f) for f in module.functions]
    for c in module.classes:
        fns += [asdict(m) for m in c.methods]
    return fns


def find_function(module, name: str | None) -> dict | None:
    if not name:
        return None
    return next((f for f in all_functions(module) if f["name"] == name), None)


def heading_symbols(md: str) -> list[str]:
    """Backticked symbols used as headings (``## `name` `` / ``### `Cls.method` ``), excluding HTTP routes."""
    out = []
    for m in re.finditer(r"^#{1,6}\s*(?:Class |Interface |Enum |Record |Module )?`([^`]+)`", md, re.M):
        sym = m.group(1).strip()
        if re.match(r"^[A-Z]+\s+/", sym) or "/" in sym or re.search(r"\.(py|js|jsx|ts|tsx|java)$", sym):
            continue
        out.append(sym.split(".")[-1])
    return out


def hallucinated_symbols(md: str, source: str) -> list[str]:
    words = set(re.findall(r"[A-Za-z_$][\w$]*", source))
    return [s for s in heading_symbols(md) if s not in words]


def split_sections(md: str, level: int) -> list[str]:
    marker = "#" * level + " "
    parts, cur = [], None
    for ln in md.splitlines():
        if ln.startswith(marker) and "`" in ln:
            if cur is not None:
                parts.append("\n".join(cur))
            cur = [ln]
        elif cur is not None:
            if re.match(rf"^#{{1,{level - 1}}}\s", ln):
                parts.append("\n".join(cur))
                cur = None
            else:
                cur.append(ln)
    if cur is not None:
        parts.append("\n".join(cur))
    return parts


def parse_project_input(text: str) -> tuple[str, dict[str, str]]:
    name = re.search(r"^Project:\s*(.+)$", text, re.M)
    files = {}
    for m in re.finditer(r"^### (\S+)\n```[\w-]*\n(.*?)\n```$", text, re.M | re.S):
        files[m.group(1)] = m.group(2) + "\n"
    return (name.group(1).strip() if name else "project"), files


def analyze_project_files(name: str, files: dict[str, str]) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="codedoc_val_"))
    try:
        root = tmp / re.sub(r"[^\w.-]", "_", name)
        for path, content in files.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        return CodeAnalyzer().analyze(root)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def same_type(a: str | None, b: str | None) -> bool:
    unescape = lambda t: t.replace("\|", "|") if t else t  # noqa: E731 — Markdown tables escape pipes
    return norm_type(unescape(a)) == norm_type(unescape(b))


# ------------------------------------------------------------------ per-task checks (return list of problems)

def check_function(r: dict) -> list[str]:
    mod = analyze_source(r["input"], f"snippet.{EXT[r['language']]}", r["language"])
    if mod.parse_error:
        return [f"input_parse_error:{mod.parse_error[:80]}"]
    doc = parse_function_doc(r["output"])
    fn = find_function(mod, doc["name"])
    if fn is None:
        return [f"documented_function_not_in_code:{doc['name']}"]
    facts = function_facts(fn, r["language"])
    problems = []
    got = [p["name"].lstrip("*") for p in doc["params"]]
    want = [p["name"].lstrip("*") for p in facts["params"]]
    if want and want[0] in {"self", "cls"} and not fn["is_method"]:  # method extracted from its class: receiver is implicit
        facts["params"] = facts["params"][1:]
        want = want[1:]
    if got != want:
        problems.append(f"param_names:{got}!={want}")
    else:
        for dp, fp in zip(doc["params"], facts["params"]):
            if not same_type(dp["type"], fp["type"]):
                problems.append(f"param_type:{dp['name']}:{dp['type']}!={fp['type']}")
    if not same_type(doc["returns"], facts["returns"]):
        problems.append(f"return_type:{doc['returns']}!={facts['returns']}")
    if sorted(doc["raises"]) != sorted(set(facts["raises"])):
        problems.append(f"raises:{sorted(doc['raises'])}!={sorted(set(facts['raises']))}")
    return problems


def check_class(r: dict) -> list[str]:
    mod = analyze_source(r["input"], f"snippet.{EXT[r['language']]}", r["language"])
    if mod.parse_error:
        return [f"input_parse_error:{mod.parse_error[:80]}"]
    doc = parse_class_doc(r["output"])
    cls = next((c for c in mod.classes if c.name == doc["name"]), None)
    if cls is None:
        return [f"documented_class_not_in_code:{doc['name']}"]
    real = {m.name for m in cls.methods}
    problems = [f"invented_method:{m}" for m in doc["methods"] if m not in real]
    public = {m.name for m in cls.methods if not m.name.startswith("_") or m.name in CONSTRUCTORS}
    missing = public - set(doc["methods"]) - CONSTRUCTORS - {cls.name}
    problems += [f"undocumented_method:{m}" for m in sorted(missing)]
    real_attrs = {a["name"] if isinstance(a, dict) else getattr(a, "name", a) for a in cls.attributes}
    problems += [f"invented_attribute:{a}" for a in doc["attributes"] if a not in real_attrs]
    return problems


def check_module(r: dict) -> list[str]:
    path = (r.get("facts") or {}).get("path") or f"module.{EXT[r['language']]}"
    mod = analyze_source(r["input"], path, r["language"])
    if mod.parse_error:
        return [f"input_parse_error:{mod.parse_error[:80]}"]
    problems = []
    contents = re.search(r"^- Functions:\s*(.*)$", r["output"], re.M)
    if contents:
        listed = re.findall(r"`([^`]+)`", contents.group(1))
        real = [f.name for f in mod.functions]
        if sorted(listed) != sorted(real):
            problems.append(f"module_functions:{sorted(listed)}!={sorted(real)}")
    contents = re.search(r"^- Classes:\s*(.*)$", r["output"], re.M)
    if contents:
        listed = re.findall(r"`([^`]+)`", contents.group(1))
        real = [c.name for c in mod.classes]
        if sorted(listed) != sorted(real):
            problems.append(f"module_classes:{sorted(listed)}!={sorted(real)}")
    names = {f["name"] for f in all_functions(mod)} | {c.name for c in mod.classes}
    for sym in heading_symbols(r["output"]):
        if sym not in names and sym != path.split("/")[-1].rsplit(".", 1)[0]:
            if not path.endswith(sym):
                problems.append(f"documented_symbol_not_in_module:{sym}")
    return problems


def api_sources_from_input(r: dict) -> dict[str, str]:
    text = r["input"]
    if "# File:" in text:
        files, cur, buf = {}, None, []
        for ln in text.splitlines():
            m = re.match(r"^#\s*File:\s*(\S+)", ln)
            if m:
                if cur:
                    files[cur] = "\n".join(buf) + "\n"
                cur, buf = m.group(1), []
            elif cur:
                buf.append(ln)
        if cur:
            files[cur] = "\n".join(buf) + "\n"
        return files
    src = re.search(r"\*\*Source:\*\*\s*`([^`:]+):\d+`", r["output"])
    label = src.group(1) if src else f"api.{EXT[r['language']]}"
    return {label: text}


def check_api(r: dict) -> list[str]:
    sources = api_sources_from_input(r)
    modules = [analyze_source(s, p, r["language"]) for p, s in sources.items()]
    if any(m.parse_error for m in modules):
        return ["input_parse_error"]
    eps = [asdict(e) for e in endpoints_for_sources(modules, sources)]
    real = {(e["method"], e["path"]): e for e in eps}
    docs = [parse_endpoint_doc(s) for s in split_sections(r["output"], 2) if re.match(r"^##\s*`[A-Z]+\s+/", s)]
    problems = []
    if len(docs) != len(eps):
        problems.append(f"endpoint_count:{len(docs)}!={len(eps)}")
    for d in docs:
        e = real.get((d["method"], d["path"]))
        if e is None:
            problems.append(f"invented_endpoint:{d['method']} {d['path']}")
            continue
        if d["path_params"] != [p["name"] for p in e["path_params"]]:
            problems.append(f"path_params:{d['method']} {d['path']}")
        if sorted(d["query_params"]) != sorted(p["name"] for p in e["query_params"]):
            problems.append(f"query_params:{d['method']} {d['path']}")
        if sorted(d["statuses"]) != sorted(x["status"] for x in e["responses"]):
            problems.append(f"statuses:{d['method']} {d['path']}:{d['statuses']}")
    return problems


def check_readme(r: dict) -> list[str]:
    name, files = parse_project_input(r["input"])
    if not files:
        return ["project_input_unparseable"]
    a = analyze_project_files(name, files)
    s, out, problems = a["summary"], r["output"], []
    for label, key in (("Source files", "source_files"), ("Functions / methods", "functions"), ("Classes", "classes"),
                       ("REST endpoints", "endpoints")):
        m = re.search(rf"^\|\s*{re.escape(label)}\s*\|\s*(\d+)\s*\|", out, re.M)
        if m and int(m.group(1)) != s.get(key, 0):
            problems.append(f"overview:{key}:{m.group(1)}!={s.get(key, 0)}")
    mods = {m["path"]: m for m in a["modules"]}
    for path, n_cls, n_fn in re.findall(r"^\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", out, re.M):
        m = mods.get(path)
        if m is None:
            problems.append(f"module_not_in_project:{path}")
        elif int(n_cls) != len(m["classes"]) or int(n_fn) != len(m["functions"]):
            problems.append(f"module_counts:{path}")
    documented = set(re.findall(r"^\|\s*`([A-Z]+)`\s*\|\s*`([^`]+)`\s*\|", out, re.M))
    real = {(e["method"], e["path"]) for e in a["endpoints"]}
    if documented != real and (documented or "## API endpoints" in out):
        problems.append(f"endpoints:{len(documented ^ real)} differences")
    return problems


def check_architecture(r: dict) -> list[str]:
    name, files = parse_project_input(r["input"])
    if not files:
        return ["project_input_unparseable"]
    a = analyze_project_files(name, files)
    arch = build_architecture(a["modules"], a["dependencies"], a["endpoints"])
    problems = []
    total = re.search(r"\*\*(\d+) source module\(s\)\*\*", r["output"])
    real_total = sum(len(v) for v in arch["layers"].values())
    if total and int(total.group(1)) != real_total:
        problems.append(f"module_total:{total.group(1)}!={real_total}")
    for layer, body in re.findall(r"^- \*\*([^*]+)\*\* \(\d+\): (.*)$", r["output"], re.M):
        listed = set(re.findall(r"`([^`]+)`", body))
        real = set(arch["layers"].get(layer, []))
        if not real:
            problems.append(f"unknown_layer:{layer}")
        elif not listed <= real:
            problems.append(f"layer_members:{layer}")
    known_files = set(files)
    for p in re.findall(r"`([\w./-]+\.(?:py|js|ts|tsx|java))`", r["output"]):
        if p not in known_files:
            problems.append(f"invented_file:{p}")
    return problems


def check_drift(r: dict) -> list[str]:
    try:
        report = json.loads(r["output"])
    except json.JSONDecodeError as exc:
        return [f"invalid_json:{exc.msg}"]
    issues = report.get("issues")
    if not isinstance(issues, list) or report.get("status") not in {"drift", "coherent"}:
        return ["invalid_report_shape"]
    problems = []
    if (report["status"] == "drift") != bool(issues) or report.get("issue_count") != len(issues):
        problems.append("status_inconsistent")
    types = {i.get("type") for i in issues}
    problems += [f"unknown_issue_type:{t}" for t in sorted(types - DRIFT_TYPES, key=str)]
    inp = r["input"]
    readme = re.search(r"### README\.md\n```markdown\n(.*?)\n```", inp, re.S)
    if readme:
        code = re.search(r"### Code \(`([^`]+)`\)\n```\w*\n(.*?)\n```", inp, re.S)
        if not code:
            return problems + ["drift_input_unparseable"]
        label, src = code.group(1), code.group(2) + "\n"
        mod = analyze_source(src, label, r["language"])
        eps = [asdict(e) for e in endpoints_for_sources([mod], {label: src})]
        stub = {"files": [{"path": label}], "modules": [mod.to_dict()]}
        again = detect_endpoint_doc_drift(eps, readme.group(1) + "\n", "README.md") + detect_readme_references(readme.group(1) + "\n", stub, "README.md")
    else:
        mod = analyze_source(inp, f"snippet.{EXT[r['language']]}", r["language"])
        if mod.parse_error:
            return problems + ["input_parse_error"]
        name = (r.get("facts") or {}).get("key", [None])[0]
        fns = all_functions(mod)
        fn = next((f for f in fns if name and f["name"].lower().replace("_", "") == name.lower().replace("_", "")), None)
        fn = fn or next((f for f in fns if f["name"] not in CONSTRUCTORS), None)
        if fn is None:
            return problems + ["no_function_in_input"]
        again = detect_function_drift(fn, r["language"], f"snippet.{EXT[r['language']]}")
    if {i["type"] for i in again} != types:
        problems.append(f"detector_disagrees:{sorted(types)}!={sorted({i['type'] for i in again})}")
    return problems


CHECKS = {"function_documentation": check_function, "class_documentation": check_class, "module_documentation": check_module,
          "api_documentation": check_api, "readme_generation": check_readme, "architecture_explanation": check_architecture,
          "drift_detection": check_drift}


def check_schema(r: dict) -> list[str]:
    problems = []
    for key, typ in REQUIRED.items():
        if not isinstance(r.get(key), typ):
            problems.append(f"schema:{key}")
    if r.get("task_type") not in TASK_TYPES:
        problems.append("schema:task_type_value")
    if r.get("language") not in LANGUAGES:
        problems.append("schema:language_value")
    if r.get("difficulty") not in DIFFICULTIES:
        problems.append("schema:difficulty_value")
    if r.get("source") not in SOURCES:
        problems.append("schema:source_value")
    if r.get("license") not in ALLOWED_LICENSES:
        problems.append("license_not_allowed")
    if r.get("source") == "github" and not (r.get("provenance") or {}).get("repo"):
        problems.append("missing_provenance")
    return problems


def validate_row(r: dict) -> list[str]:
    problems = check_schema(r)
    if problems:
        return problems
    if r["task_type"] != "drift_detection":
        if not has_valid_markdown_structure(r["output"]):
            problems.append("markdown_structure")
        if r["task_type"] in {"function_documentation", "class_documentation", "module_documentation"}:
            problems += [f"hallucinated_symbol:{s}" for s in hallucinated_symbols(r["output"], r["input"])]
    try:
        problems += CHECKS[r["task_type"]](r)
    except Exception as exc:  # a crash in a checker is a failure of the example, never a silent pass
        problems.append(f"checker_error:{type(exc).__name__}:{str(exc)[:80]}")
    return problems


def validate(rows: list[dict]) -> tuple[list[dict], list[dict], Counter]:
    ok, bad, reasons = [], [], Counter()
    for r in rows:
        problems = validate_row(r)
        if problems:
            reasons.update(p.split(":")[0] for p in problems)
            bad.append({**r, "verified": False, "rejection_reasons": problems})
        else:
            ok.append({**r, "verified": True, "validation": {"method": "static_reanalysis", "task_checks": r["task_type"]}})
    return ok, bad, reasons


def main() -> None:
    ap = argparse.ArgumentParser(description="Validate examples against a static re-analysis of their input")
    ap.add_argument("--input", type=Path, default=PROCESSED / "deduplicated.jsonl")
    args = ap.parse_args()
    rows = read_jsonl(args.input)
    ok, bad, reasons = validate(rows)
    write_jsonl(PROCESSED / "validated.jsonl", ok)
    write_jsonl(PROCESSED / "validation_rejected.jsonl", bad)
    by_task = Counter(r["task_type"] for r in bad)
    summary = {"input": len(rows), "verified": len(ok), "rejected": len(bad), "rejected_by_task": dict(by_task),
               "rejection_reasons": dict(reasons)}
    write_json(PROCESSED / "validation_summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
