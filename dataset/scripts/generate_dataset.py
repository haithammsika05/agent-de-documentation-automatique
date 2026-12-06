"""Step 1 — Generate the DocuAgent-CodeDoc dataset (raw) → dataset/raw/codedoc_raw.jsonl

Two kinds of sources, always labelled:
* ``source = "github"``   – real code collected from permissively licensed repositories
  (dataset/raw/github_collected). The output is produced by DocuAgent's static analysis plus the
  original author's docstrings; descriptions absent from the code are written as "not documented".
* ``source = "synthetic"`` – code rendered from specifications authored for this project
  (dataset/scripts/specs). Descriptions are authored in the spec; every technical fact of the output
  (names, parameters, types, returns, exceptions, HTTP methods/paths/statuses) is extracted by the
  static analyzer from the generated code and cross-checked against the spec. Mismatches are dropped.

Nothing produced here is presented as human-verified: ``verified`` is set later by validate_dataset.py
(automatic code/documentation consistency checks).
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import re
import shutil
import sys
import tempfile
import textwrap
from collections import Counter
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.analyzers.engine import CodeAnalyzer, analyze_source, endpoints_for_sources  # noqa: E402
from app.generators.architecture import build_architecture  # noqa: E402
from app.generators.markdown import (  # noqa: E402
    function_facts,
    render_class_doc,
    render_endpoint_doc,
    render_function_doc,
    render_module_doc,
)
from app.generators.readme import detect_run_commands, generate_readme  # noqa: E402
from app.services.drift_detector import (  # noqa: E402
    detect_endpoint_doc_drift,
    detect_function_drift,
    detect_readme_references,
)
from dataset.scripts.codegen import exc_for, fill, ident, pascal, render_class, render_function, type_for  # noqa: E402
from dataset.scripts.specs import api as API  # noqa: E402
from dataset.scripts.specs.classes import CLASSES  # noqa: E402
from dataset.scripts.specs.functions import FUNCTIONS  # noqa: E402

RAW_DIR = ROOT / "dataset" / "raw"
GITHUB_DIR = RAW_DIR / "github_collected"
OUT_FILE = RAW_DIR / "codedoc_raw.jsonl"
ALLOWED_LICENSES = {"MIT", "BSD-3-Clause", "Apache-2.0", "BSD-2-Clause", "ISC"}
EXT = {"python": "py", "javascript": "js", "typescript": "ts", "java": "java"}
FENCE = {"python": "python", "javascript": "javascript", "typescript": "typescript", "java": "java"}
SYNTH_LICENSE = "MIT (DocuAgent synthetic)"
MAX_INPUT_CHARS = 9000

TARGETS = {"function_documentation": 350, "class_module_documentation": 250, "api_documentation": 300,
           "readme_generation": 200, "architecture_explanation": 200, "drift_detection": 200}

INSTRUCTIONS = {
    "function_documentation": [
        "Generate technical documentation for the given {lang} function.",
        "Document the following {lang} function: purpose, parameters, return value and exceptions. Use only facts visible in the code.",
        "Write the Markdown reference entry for this {lang} function. Mark anything that cannot be deduced from the code as unknown.",
        "Produce structured documentation (signature, parameters table, returns, raises) for the {lang} function below.",
    ],
    "class_documentation": [
        "Generate technical documentation for the given {lang} class, including its attributes and methods.",
        "Document this {lang} class: responsibility, attributes and every method.",
        "Write Markdown reference documentation for the {lang} class below. Do not invent members that are not in the code.",
    ],
    "module_documentation": [
        "Generate the documentation of the {lang} module `{path}`: purpose, imports, contents and each function or class.",
        "Document the module `{path}` ({lang}). List its imports and document every public element.",
    ],
    "api_documentation": [
        "Document the REST endpoints defined in this {framework} code: method, path, parameters, request body and responses.",
        "Generate API reference documentation for the following {framework} routes. Only list HTTP status codes that appear in the code.",
        "Write the endpoint documentation for this {framework} {lang} file.",
    ],
    "readme_generation": [
        "Generate a README.md for this project from its source files.",
        "Write the README of the following {framework} project: overview, stack, installation, running, endpoints and structure.",
        "Create project documentation (README.md) using only what can be deduced from these files.",
    ],
    "architecture_explanation": [
        "Explain the architecture of this project: layers, entry points, dependencies between modules and data flow.",
        "Describe how the following {framework} project is organised (layers and module relationships).",
        "Produce an architecture overview of this codebase from its file tree and source files.",
    ],
    "drift_detection_function": [
        "Compare the documentation comment of this {lang} function with its implementation and report every inconsistency as JSON.",
        "Detect documentation drift in the following {lang} code. Answer with a JSON report (status and issues).",
    ],
    "drift_detection_readme": [
        "Compare the README excerpt with the {framework} code and report outdated, missing or incorrect documentation as JSON.",
        "Check whether this README still matches the API implemented in the code. Return a JSON drift report.",
    ],
}


def ex(task: str, language: str, framework: str | None, instruction: str, inp: str, out: str, difficulty: str, source: str,
       groups: list[str], facts: dict, origin: str, license: str = SYNTH_LICENSE, provenance: dict | None = None) -> dict:
    return {"id": None, "task_type": task, "language": language, "framework": framework, "instruction": instruction,
            "input": inp, "output": out, "difficulty": difficulty, "source": source, "verified": False,
            "license": license, "provenance": provenance or {"generator": "dataset/scripts/generate_dataset.py"},
            "output_origin": origin, "group_keys": groups, "facts": facts}


def fn_difficulty(code: str, n_params: int, n_raises: int) -> str:
    lines = len([ln for ln in code.splitlines() if ln.strip()])
    if lines > 18 or n_params >= 4 or n_raises >= 2:
        return "hard"
    if lines <= 7 and n_params <= 2 and n_raises == 0:
        return "easy"
    return "medium"


def pick_fn(module, spec_name: str | None = None):
    fns = list(module.functions) + [m for c in module.classes for m in c.methods if c.name.endswith("Util") and m.name != c.name]
    if spec_name:
        fns = [f for f in fns if f.name == spec_name] or fns
    return asdict(fns[0]) if fns else None


# ============================================================ functions

def spec_descriptions(spec: dict, lang: str) -> dict:
    names = [p[0] for p in spec["params"]]
    return {
        "summary": spec["summary"],
        "param_descriptions": {ident(p[0], lang): fill(p[2], lang, names) for p in spec["params"]},
        "return_description": fill(spec["returns"][1], lang, names),
        "raise_descriptions": {e: fill(d, lang, names) for e, d in exc_for(spec["raises"], lang)},
    }


def check_function_against_spec(fn: dict, spec: dict, lang: str) -> list[str]:
    problems = []
    got = [p["name"] for p in fn["params"]]
    exp = [ident(p[0], lang) for p in spec["params"]]
    if got != exp:
        problems.append(f"params {got} != spec {exp}")
    if lang in {"python", "typescript", "java"}:
        for p, sp in zip(fn["params"], spec["params"]):
            if (p.get("type") or "").replace(" ", "") != (type_for(sp[1], lang) or "").replace(" ", ""):
                problems.append(f"type of {p['name']}: {p.get('type')} != {type_for(sp[1], lang)}")
        if (fn.get("returns") or "").replace(" ", "") != (type_for(spec["returns"][0], lang) or "").replace(" ", ""):
            problems.append(f"return {fn.get('returns')} != {type_for(spec['returns'][0], lang)}")
    exp_raises = sorted(e for e, _ in exc_for(spec["raises"], lang))
    if sorted(fn.get("raises", [])) != exp_raises:
        problems.append(f"raises {fn.get('raises')} != {exp_raises}")
    return problems


def function_examples(rng: random.Random, rejected: Counter) -> list[dict]:
    out = []
    for spec in FUNCTIONS:
        for lang in ("python", "javascript", "typescript", "java"):
            if ("javascript" if lang == "typescript" else lang) not in spec["impl"]:
                continue
            comment = rng.choices(["none", "summary", "full", "inline"], [0.4, 0.2, 0.2, 0.2])[0]
            code = render_function(spec, lang, comment)
            mod = analyze_source(code, f"snippet.{EXT[lang]}", lang)
            fn = pick_fn(mod, ident(spec["name"], lang))
            if mod.parse_error or fn is None:
                rejected["function:parse"] += 1
                continue
            problems = check_function_against_spec(fn, spec, lang)
            if problems:
                rejected["function:spec_mismatch"] += 1
                continue
            output = render_function_doc(fn, lang, **spec_descriptions(spec, lang))
            out.append(ex("function_documentation", lang, None, rng.choice(INSTRUCTIONS["function_documentation"]).format(lang=lang.capitalize() if lang != "javascript" else "JavaScript"),
                          code, output, fn_difficulty(code, len(spec["params"]), len(spec["raises"])), "synthetic",
                          [f"spec:fn:{spec['name']}"], {"kind": "function", **function_facts(fn, lang), "comment_state": comment}, "authored_spec+static_analysis"))
    return out


def _fix_real_python(code: str) -> str | None:
    for candidate in (code, code.splitlines()[0] + "\n" + textwrap.indent(textwrap.dedent("\n".join(code.splitlines()[1:])), "    ")):
        try:
            ast.parse(candidate)
            return candidate
        except SyntaxError:
            continue
    return None


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()] if path.exists() else []


def real_function_examples(rng: random.Random, rejected: Counter) -> list[dict]:
    rows = load_jsonl(GITHUB_DIR / "github_functions_a.jsonl") + load_jsonl(GITHUB_DIR / "github_functions_b.jsonl")
    seen, out = set(), []
    for r in rows:
        lang = r.get("language")
        if r.get("license") not in ALLOWED_LICENSES:
            rejected["real_function:license"] += 1
            continue
        if lang not in {"python", "javascript"}:
            rejected["real_function:unsupported_language"] += 1
            continue
        code = r["code"].strip("\n")
        if code in seen:
            rejected["real_function:duplicate"] += 1
            continue
        seen.add(code)
        if lang == "python":
            code = _fix_real_python(code)
            if code is None:
                rejected["real_function:parse"] += 1
                continue
        mod = analyze_source(code, r.get("file_path", f"snippet.{EXT[lang]}").rsplit("/", 1)[-1], lang)
        fn = pick_fn(mod)
        if fn is None or (mod.parse_error and lang == "python"):
            rejected["real_function:parse"] += 1
            continue
        fn["params"] = [p for p in fn["params"] if p["name"] not in {"self", "cls"}]
        output = render_function_doc(fn, lang)
        prov = {"repo": r["repo"], "commit": r.get("commit"), "path": r.get("file_path"), "symbol": r.get("symbol")}
        out.append(ex("function_documentation", lang, None, rng.choice(INSTRUCTIONS["function_documentation"]).format(lang="Python" if lang == "python" else "JavaScript"),
                      code, output, fn_difficulty(code, len(fn["params"]), len(fn["raises"])), "github", [f"repo:{r['repo']}"],
                      {"kind": "function", **function_facts(fn, lang), "comment_state": "original"}, "static_analysis+original_docstring",
                      license=r["license"], provenance=prov))
    return out


# ============================================================ classes & modules

def class_output(cls: dict, lang: str, spec: dict | None) -> str:
    if spec is None:
        parts = [render_class_doc(cls, lang)]
        parts += [render_function_doc(m, lang, heading_level=3) for m in cls["methods"]]
        return "\n".join(parts)
    mspecs = {ident(m["name"], lang): m for m in spec["methods"]}
    summaries = {k: v["summary"] for k, v in mspecs.items()}
    parts = [render_class_doc(cls, lang, summary=spec["summary"], method_summaries=summaries)]
    for m in cls["methods"]:
        ms = mspecs.get(m["name"])
        if ms is None:  # constructor
            parts.append(render_function_doc(m, lang, heading_level=3, summary=f"Creates a new `{spec['name']}` instance."))
            continue
        parts.append(render_function_doc(m, lang, heading_level=3, **spec_descriptions(ms, lang)))
    return "\n".join(parts)


def class_examples(rng: random.Random, rejected: Counter) -> list[dict]:
    out = []
    for spec in CLASSES:
        for lang in ("python", "javascript", "typescript", "java"):
            il = "javascript" if lang == "typescript" else lang
            if not any(il in m["impl"] for m in spec["methods"]):
                continue
            comment = rng.choice(["none", "summary", "full"])
            mcomment = rng.choice(["none", "summary", "full"])
            code = render_class(spec, lang, comment, mcomment)
            mod = analyze_source(code, f"{spec['name']}.{EXT[lang]}", lang)
            if mod.parse_error or not mod.classes:
                rejected["class:parse"] += 1
                continue
            cls = asdict(mod.classes[0])
            expected_methods = [ident(m["name"], lang) for m in spec["methods"] if il in m["impl"]]
            got = [m["name"] for m in cls["methods"] if m["name"] not in {"__init__", "constructor", spec["name"]}]
            if got != expected_methods:
                rejected["class:spec_mismatch"] += 1
                continue
            n = len(cls["methods"])
            diff = "easy" if n <= 2 else "hard" if n >= 4 or len(code.splitlines()) > 60 else "medium"
            out.append(ex("class_documentation", lang, None, rng.choice(INSTRUCTIONS["class_documentation"]).format(lang=lang.capitalize() if lang != "javascript" else "JavaScript"),
                          code, class_output(cls, lang, spec), diff, "synthetic", [f"spec:cls:{spec['name']}"],
                          {"kind": "class", "name": cls["name"], "methods": [m["name"] for m in cls["methods"]],
                           "attributes": [a["name"] for a in cls["attributes"]]}, "authored_spec+static_analysis"))
    return out


SPEC_BUCKETS = 10


def synthetic_module_examples(rng: random.Random, rejected: Counter, n_target: int) -> list[dict]:
    out = []
    areas = ["utils", "core", "helpers", "lib", "common", "services", "domain", "tools"]
    attempts = 0
    while len(out) < n_target and attempts < n_target * 5:
        attempts += 1
        lang = rng.choice(["python", "python", "javascript", "typescript"])
        il = "javascript" if lang == "typescript" else lang
        # modules only combine specs of the same bucket, so a module never links every spec together
        # (otherwise the leakage-free split would have to put all synthetic functions in one split)
        bucket = rng.randrange(SPEC_BUCKETS)
        pool = [s for i, s in enumerate(FUNCTIONS) if il in s["impl"] and i % SPEC_BUCKETS == bucket]
        if len(pool) < 2:
            continue
        specs = rng.sample(pool, min(len(pool), rng.choice([2, 3, 3, 4])))
        stem = f"{specs[0]['name'].split('_')[0]}_{rng.choice(['utils', 'helpers', 'tools', 'ops'])}"
        path = f"{rng.choice(areas)}/{stem if lang == 'python' else ident(stem, lang)}.{EXT[lang]}"
        header_state = rng.choice(["none", "doc"])
        names = ", ".join(f"`{ident(s['name'], lang)}`" for s in specs)
        summary = f"Provides {len(specs)} helper functions: {names}."
        parts = []
        if header_state == "doc":
            parts.append(f'"""{summary}"""\n' if lang == "python" else f"/**\n * {summary}\n */\n")
        for s in specs:
            parts.append(render_function(s, lang, rng.choice(["none", "summary", "full", "inline"])))
        code = ("\n\n" if lang == "python" else "\n").join(parts)
        mod = analyze_source(code, path, lang)
        if mod.parse_error or len(mod.functions) != len(specs):
            rejected["module:parse"] += 1
            continue
        mdict = mod.to_dict()
        doc_parts = [render_module_doc(mdict, summary=summary, include_details=False)]
        by_name = {ident(s["name"], lang): s for s in specs}
        for f in mdict["functions"]:
            doc_parts.append(render_function_doc(f, lang, **spec_descriptions(by_name[f["name"]], lang)))
        diff = "medium" if len(specs) <= 3 else "hard"
        out.append(ex("module_documentation", lang, None, rng.choice(INSTRUCTIONS["module_documentation"]).format(lang=lang, path=path),
                      code, "\n".join(doc_parts), diff, "synthetic", [f"spec:fn:{s['name']}" for s in specs],
                      {"kind": "module", "path": path, "functions": [f["name"] for f in mdict["functions"]], "classes": [],
                       "imports": [i["module"] for i in mdict["imports"]]}, "authored_spec+static_analysis"))
    return out


def real_projects() -> list[dict]:
    projects = []
    for p in load_jsonl(GITHUB_DIR / "github_projects.jsonl"):
        sf = p["source_files"]
        if isinstance(sf, str):
            sf = ast.literal_eval(sf)
        p["source_files"] = sf
        projects.append(p)
    return projects


def real_module_and_class_examples(rng: random.Random, rejected: Counter) -> list[dict]:
    out = []
    for p in real_projects():
        if p.get("license") not in ALLOWED_LICENSES:
            rejected["real_module:license"] += 1
            continue
        for f in p["source_files"]:
            lang = f.get("language", "").lower()
            if lang not in {"python", "javascript"}:
                continue
            code = f["code"]
            mod = analyze_source(code, f["file_path"], lang)
            if mod.parse_error:
                rejected["real_module:parse"] += 1
                continue
            prov = {"repo": p["repo"], "commit": p.get("commit"), "path": f["file_path"]}
            mdict = mod.to_dict()
            if (mdict["functions"] or mdict["classes"]) and len(code) <= MAX_INPUT_CHARS:
                doc = render_module_doc(mdict, include_details=True)
                if len(doc) <= 14000:
                    diff = "hard" if len(code) > 4000 else "medium"
                    out.append(ex("module_documentation", lang, p.get("framework"), rng.choice(INSTRUCTIONS["module_documentation"]).format(lang=lang, path=f["file_path"]),
                                  code, doc, diff, "github", [f"repo:{p['repo']}"],
                                  {"kind": "module", "path": f["file_path"], "functions": [x["name"] for x in mdict["functions"]],
                                   "classes": [c["name"] for c in mdict["classes"]], "imports": [i["module"] for i in mdict["imports"]]},
                                  "static_analysis+original_docstring", license=p["license"], provenance=prov))
            lines = code.splitlines()
            for cls in mdict["classes"]:
                if not cls["methods"]:
                    continue
                snippet = "\n".join(lines[cls["start_line"] - 1 : cls["end_line"]])
                if len(snippet) > 5000:
                    continue
                sub = analyze_source(snippet, f["file_path"], lang)
                if sub.parse_error or not sub.classes:
                    continue
                c = asdict(sub.classes[0])
                n = len(c["methods"])
                out.append(ex("class_documentation", lang, p.get("framework"), rng.choice(INSTRUCTIONS["class_documentation"]).format(lang=lang.capitalize()),
                              snippet, class_output(c, lang, None), "easy" if n <= 2 else "hard" if n >= 5 else "medium", "github",
                              [f"repo:{p['repo']}"], {"kind": "class", "name": c["name"], "methods": [m["name"] for m in c["methods"]],
                                                      "attributes": [a["name"] for a in c["attributes"]]},
                              "static_analysis+original_docstring", license=p["license"], provenance={**prov, "symbol": c["name"]}))
    return out


# ============================================================ API

RES_CLUSTERS = {r["name"]: f"apicluster:{i // 2}" for i, r in enumerate(API.RESOURCES)}
FRAMEWORKS = ["fastapi", "flask", "django", "express", "express_ts", "spring"]


def api_sources(fw: str, code: str, res: dict) -> dict[str, str]:
    if fw == "django":
        return API.split_files(code)
    return {f"{res['plural']}.{EXT[API.FRAMEWORK_META[fw][0]]}" if fw != "spring" else f"{pascal(res['name'])}Controller.java": code}


def analyze_api(fw: str, code: str, res: dict) -> list[dict]:
    sources = api_sources(fw, code, res)
    lang = API.FRAMEWORK_META[fw][0]
    modules = [analyze_source(src, path, lang) for path, src in sources.items()]
    if any(m.parse_error for m in modules):
        return []
    return [asdict(e) for e in endpoints_for_sources(modules, sources)]


def check_endpoints(found: list[dict], res: dict, ops: list[str], fw: str, prefix: bool) -> list[str]:
    problems = []
    dj = API.django_expected_paths(res, ops) if fw == "django" else {}
    for op in ops:
        e = API.expected(res, op, fw, prefix)
        path = dj.get(op, e["path"])
        match = [x for x in found if x["method"] == e["method"] and x["path"] == path]
        if len(match) != 1:
            problems.append(f"{op}: endpoint {e['method']} {path} not found ({[(x['method'], x['path']) for x in found]})")
            continue
        m = match[0]
        if [p["name"] for p in m["path_params"]] != e["path_params"]:
            problems.append(f"{op}: path params {[p['name'] for p in m['path_params']]} != {e['path_params']}")
        if sorted(p["name"] for p in m["query_params"]) != sorted(e["query_params"]):
            problems.append(f"{op}: query {[p['name'] for p in m['query_params']]} != {e['query_params']}")
        if bool(m["body"]) != e["has_body"] and fw != "django":
            problems.append(f"{op}: body {m['body']} expected={e['has_body']}")
        if sorted(r["status"] for r in m["responses"]) != e["statuses"]:
            problems.append(f"{op}: statuses {sorted(r['status'] for r in m['responses'])} != {e['statuses']}")
    if len(found) != len(ops):
        problems.append(f"{len(found)} endpoints detected for {len(ops)} operations")
    return problems


def endpoint_facts(eps: list[dict]) -> list[dict]:
    return [{"method": e["method"], "path": e["path"], "path_params": [p["name"] for p in e["path_params"]],
             "query_params": [p["name"] for p in e["query_params"]], "statuses": [r["status"] for r in e["responses"]]} for e in eps]


def api_output(eps: list[dict], res: dict, file_label: str) -> str:
    summaries = {}
    for op in API.ops_for(res):
        summaries[op] = API.summary_for(res, op)
    parts = [] if len(eps) == 1 else [f"# API documentation — `{file_label}`", "", f"{len(eps)} endpoint(s) detected.", ""]
    for e in eps:
        op = guess_op(e, res)
        parts.append(render_endpoint_doc(e, summary=summaries.get(op)))
    return "\n".join(parts)


def guess_op(e: dict, res: dict) -> str:
    a = (res.get("action") or {}).get("name", "#").replace("_", "-")
    path = e["path"].rstrip("/")
    if path.endswith("/" + a):
        return "action"
    has_id = "{" in path
    return {("GET", False): "list", ("GET", True): "get", ("POST", False): "create", ("PUT", True): "update",
            ("DELETE", True): "delete"}.get((e["method"], has_id), "list")


def api_examples(rng: random.Random, rejected: Counter, n_target: int) -> list[dict]:
    combos = [(res, fw) for res in API.RESOURCES for fw in FRAMEWORKS]
    rng.shuffle(combos)
    plan: list[tuple[dict, str, list[str]]] = []
    for res, fw in combos:
        ops = API.ops_for(res)
        rng.shuffle(ops)
        plan.append((res, fw, [ops[0]]))
        k = rng.choice([2, 3, 3, 4])
        plan.append((res, fw, sorted(ops[1 : 1 + k], key=API.OPS.index)))
    extra = [(res, fw, [rng.choice(API.ops_for(res))]) for res, fw in combos]
    out: list[dict] = []
    seen: set[tuple] = set()
    for res, fw, ops in plan + extra:
        if len(out) >= n_target:
            break
        if not ops or (res["name"], fw, tuple(ops)) in seen:
            continue
        seen.add((res["name"], fw, tuple(ops)))
        with_doc = rng.random() < 0.4
        prefix = rng.random() < 0.5
        code = API.render(fw, res, ops, with_doc, prefix)
        eps = analyze_api(fw, code, res)
        problems = check_endpoints(eps, res, ops, fw, prefix)
        if problems:
            rejected["api:spec_mismatch"] += 1
            continue
        lang, framework = API.FRAMEWORK_META[fw]
        label = next(iter(api_sources(fw, code, res)))
        n = len(ops)
        diff = "easy" if n == 1 and ops[0] in {"list", "get", "delete"} else "hard" if n >= 3 else "medium"
        out.append(ex("api_documentation", lang, framework, rng.choice(INSTRUCTIONS["api_documentation"]).format(framework=framework, lang=lang),
                      code, api_output(eps, res, label), diff, "synthetic", [RES_CLUSTERS[res["name"]]],
                      {"kind": "api", "endpoints": endpoint_facts(eps)}, "authored_spec+static_analysis"))
    return out


# ============================================================ projects (README + architecture)

LAYOUTS = {"layered": "a layered layout (routes → services → repositories)", "flat": "a flat layout (few files at the root)",
           "feature": "a feature-based layout (one folder per resource)"}


def _py_service(res: dict, base_pkg: str) -> tuple[str, str]:
    N, n = pascal(res["name"]), res["name"]
    idt = "int" if res["id_type"] == "int" else "str"
    repo = (f'"""In-memory storage for {res["plural"]}."""\n\n\nclass {N}Repository:\n    def __init__(self) -> None:\n        self._items: dict[{idt}, dict] = {{}}\n\n'
            f"    def get(self, item_id: {idt}) -> dict | None:\n        return self._items.get(item_id)\n\n"
            f"    def save(self, item_id: {idt}, data: dict) -> dict:\n        self._items[item_id] = data\n        return data\n")
    service = (f"from {base_pkg}.repositories.{n}_repository import {N}Repository\n\n\nclass {N}Service:\n"
               f'    """Business rules for {res["plural"]}."""\n\n    def __init__(self) -> None:\n        self.repository = {N}Repository()\n\n'
               f"    def find(self, item_id: {idt}) -> dict | None:\n        return self.repository.get(item_id)\n")
    return repo, service


def build_project(rng: random.Random, fw: str, resources: list[dict], layout: str, extras: set[str]) -> tuple[str, dict[str, str]]:
    name = f"{resources[0]['name'].replace('_', '-')}-{rng.choice(['api', 'service', 'backend', 'server', 'app'])}"
    files: dict[str, str] = {}
    lang = API.FRAMEWORK_META[fw][0]
    if fw == "fastapi":
        files["requirements.txt"] = "fastapi\nuvicorn\npydantic\n" + ("pytest\nhttpx\n" if "tests" in extras else "")
        pkg = "app"
        imports, includes = [], []
        for r in resources:
            ops = rng.sample(API.ops_for(r), k=min(len(API.ops_for(r)), rng.choice([2, 3])))
            ops.sort(key=API.OPS.index)
            code = API.render("fastapi", r, ops, rng.random() < 0.5, True)
            if layout == "flat":
                path, mod = f"{r['plural']}.py", r["plural"]
            elif layout == "feature":
                path, mod = f"{pkg}/{r['plural']}/router.py", f"{pkg}.{r['plural']}.router"
                files[f"{pkg}/{r['plural']}/__init__.py"] = ""
            else:
                path, mod = f"{pkg}/routes/{r['plural']}.py", f"{pkg}.routes.{r['plural']}"
                repo, service = _py_service(r, pkg)
                files[f"{pkg}/repositories/{r['name']}_repository.py"] = repo
                files[f"{pkg}/services/{r['name']}_service.py"] = service
                code = f"from {pkg}.services.{r['name']}_service import {pascal(r['name'])}Service\n" + code + f"\nservice = {pascal(r['name'])}Service()\n"
            files[path] = code
            alias = f"{r['plural']}_router"
            imports.append(f"from {mod} import router as {alias}")
            includes.append(f"app.include_router({alias})")
        if layout != "flat":
            files[f"{pkg}/__init__.py"] = ""
        doc = f'"""Entry point of the {name} service."""\n\n' if rng.random() < 0.5 else ""
        main = f"{doc}from fastapi import FastAPI\n\n" + "\n".join(imports) + f'\n\napp = FastAPI(title="{name}")\n' + "\n".join(includes) + "\n"
        files["main.py" if layout == "flat" else f"{pkg}/main.py"] = main
        if "tests" in extras:
            entry = "main" if layout == "flat" else f"{pkg}.main"
            files["tests/test_api.py"] = (f"from fastapi.testclient import TestClient\n\nfrom {entry} import app\n\nclient = TestClient(app)\n\n\n"
                                          f"def test_app_starts():\n    assert client.get('/docs').status_code == 200\n")
    elif fw == "flask":
        files["requirements.txt"] = "flask\n" + ("pytest\n" if "tests" in extras else "")
        regs, imps = [], []
        for r in resources:
            ops = sorted(rng.sample(API.ops_for(r), k=min(len(API.ops_for(r)), rng.choice([2, 3]))), key=API.OPS.index)
            code = API.render("flask", r, ops, rng.random() < 0.5, rng.random() < 0.5)
            path = f"{r['plural']}.py" if layout == "flat" else f"routes/{r['plural']}.py" if layout == "layered" else f"{r['plural']}/views.py"
            if layout == "feature":
                files[f"{r['plural']}/__init__.py"] = ""
            files[path] = code
            mod = path.removesuffix(".py").replace("/", ".")
            imps.append(f"from {mod} import bp as {r['plural']}_bp")
            regs.append(f"    app.register_blueprint({r['plural']}_bp)")
        if layout == "layered":
            files["routes/__init__.py"] = ""
        files["app.py"] = ("from flask import Flask\n\n" + "\n".join(imps) + "\n\n\ndef create_app() -> Flask:\n    \"\"\"Application factory.\"\"\"\n"
                           "    app = Flask(__name__)\n" + "\n".join(regs) + "\n    return app\n\n\napp = create_app()\n")
    elif fw == "django":
        r = resources[0]
        ops = sorted(rng.sample(API.ops_for(r), k=min(len(API.ops_for(r)), rng.choice([2, 3, 4]))), key=API.OPS.index)
        code = API.render("django", r, ops, rng.random() < 0.5, False)
        for path, src in API.split_files(code).items():
            files[path] = src
        N = pascal(r["name"])
        fields = "\n".join(f"    {f} = models.{ {'str': 'CharField(max_length=200)', 'int': 'IntegerField()', 'float': 'FloatField()', 'bool': 'BooleanField(default=False)'}[t]}" for f, t in r["fields"])
        files[f"{r['plural']}/models.py"] = f"from django.db import models\n\n\nclass {N}(models.Model):\n{fields}\n"
        files[f"{r['plural']}/serializers.py"] = (f"from rest_framework import serializers\n\nfrom .models import {N}\n\n\nclass {N}Serializer(serializers.ModelSerializer):\n"
                                                  f"    class Meta:\n        model = {N}\n        fields = \"__all__\"\n")
        files[f"{r['plural']}/__init__.py"] = ""
        files["config/__init__.py"] = ""
        files["config/urls.py"] = f'from django.urls import include, path\n\nurlpatterns = [\n    path("", include("{r["plural"]}.urls")),\n]\n'
        files["manage.py"] = ('import os\nimport sys\n\n\ndef main() -> None:\n    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")\n'
                              "    from django.core.management import execute_from_command_line\n\n    execute_from_command_line(sys.argv)\n\n\n"
                              'if __name__ == "__main__":\n    main()\n')
        files["requirements.txt"] = "django\ndjangorestframework\n"
        resources = [r]
    elif fw in {"express", "express_ts"}:
        ts = fw == "express_ts"
        ext = "ts" if ts else "js"
        uses = []
        for r in resources:
            ops = sorted(rng.sample(API.ops_for(r), k=min(len(API.ops_for(r)), rng.choice([2, 3]))), key=API.OPS.index)
            code = API.render(fw, r, ops, rng.random() < 0.5, False)
            path = f"src/routes/{r['plural']}.{ext}" if layout != "feature" else f"src/{r['plural']}/{r['plural']}.routes.{ext}"
            if layout == "layered":
                svc = f"src/services/{API.camel(r['name'])}Service.{ext}"
                files[svc] = (f"/** Business logic for {r['plural']}. */\n" if rng.random() < 0.5 else "") + (
                    f"export function validate{pascal(r['name'])}(data{': Record<string, unknown>' if ts else ''}){': boolean' if ts else ''} {{\n"
                    f"  return {' && '.join(f'data.{API.camel(f)} !== undefined' for f, _ in r['fields'])};\n}}\n" if ts else
                    f"function validate{pascal(r['name'])}(data) {{\n  return {' && '.join(f'data.{API.camel(f)} !== undefined' for f, _ in r['fields'])};\n}}\n\nmodule.exports = {{ validate{pascal(r['name'])} }};\n")
                rel = f"../services/{API.camel(r['name'])}Service"
                code = (f"import {{ validate{pascal(r['name'])} }} from '{rel}';\n" if ts else f"const {{ validate{pascal(r['name'])} }} = require('{rel}');\n") + code
            files[path] = code
            rel_route = "./" + path.removeprefix("src/").removesuffix(f".{ext}")
            uses.append((API.camel(r["plural"]) + "Router", rel_route))
        if ts:
            server = "import express from 'express';\n" + "".join(f"import {v} from '{p}';\n" for v, p in uses) + "\nconst app = express();\napp.use(express.json());\n"
        else:
            server = "const express = require('express');\n" + "".join(f"const {v} = require('{p}');\n" for v, p in uses) + "\nconst app = express();\napp.use(express.json());\n"
        server += "".join(f"app.use({v});\n" for v, _ in uses) + "\nconst port = process.env.PORT || 3000;\napp.listen(port, () => console.log(`listening on ${port}`));\n"
        files[f"src/server.{ext}"] = server
        pkg = {"name": name, "version": "1.0.0", "main": f"src/server.{ext}",
               "scripts": {"start": "ts-node src/server.ts" if ts else "node src/server.js"},
               "dependencies": {"express": "^4.19.2"}}
        if ts:
            pkg["devDependencies"] = {"typescript": "^5.4.0", "ts-node": "^10.9.2", "@types/express": "^4.17.21"}
            files["tsconfig.json"] = json.dumps({"compilerOptions": {"target": "ES2020", "module": "commonjs", "strict": True, "esModuleInterop": True}}, indent=2) + "\n"
        files["package.json"] = json.dumps(pkg, indent=2) + "\n"
    elif fw == "spring":
        files["pom.xml"] = ("<project>\n  <modelVersion>4.0.0</modelVersion>\n  <groupId>com.example</groupId>\n"
                            f"  <artifactId>{name}</artifactId>\n  <version>1.0.0</version>\n  <dependencies>\n    <dependency>\n"
                            "      <groupId>org.springframework.boot</groupId>\n      <artifactId>spring-boot-starter-web</artifactId>\n"
                            "    </dependency>\n  </dependencies>\n</project>\n")
        files["src/main/java/com/example/Application.java"] = ("package com.example;\n\nimport org.springframework.boot.SpringApplication;\n"
                                                              "import org.springframework.boot.autoconfigure.SpringBootApplication;\n\n@SpringBootApplication\n"
                                                              "public class Application {\n    public static void main(String[] args) {\n"
                                                              "        SpringApplication.run(Application.class, args);\n    }\n}\n")
        for r in resources:
            ops = sorted(rng.sample(API.ops_for(r), k=min(len(API.ops_for(r)), rng.choice([2, 3]))), key=API.OPS.index)
            N, pkgname = pascal(r["name"]), r["plural"].replace("_", "")
            base = f"src/main/java/com/example/{pkgname}"
            files[f"{base}/{N}Controller.java"] = API.render("spring", r, ops, rng.random() < 0.5, False)
            idj = "Long" if r["id_type"] == "int" else "String"
            comps = [f"{idj} id"] + [f"{API.JAVA_T[t]} {API.camel(f)}" for f, t in r["fields"]]
            if r.get("action"):
                comps.append(f"boolean {API.camel(r['action']['name'])}Done")
            files[f"{base}/{N}.java"] = f"package com.example.{pkgname};\n\npublic record {N}({', '.join(comps)}) {{\n}}\n"
    if "docker" in extras:
        if lang == "python":
            cmd = '["python", "manage.py", "runserver", "0.0.0.0:8000"]' if fw == "django" else '["uvicorn", "app.main:app", "--host", "0.0.0.0"]' if fw == "fastapi" and layout != "flat" else '["python", "-m", "flask", "run", "--host=0.0.0.0"]' if fw == "flask" else '["uvicorn", "main:app", "--host", "0.0.0.0"]'
            files["Dockerfile"] = f"FROM python:3.11-slim\nWORKDIR /app\nCOPY . .\nRUN pip install -r requirements.txt\nCMD {cmd}\n"
        elif lang in {"javascript", "typescript"}:
            files["Dockerfile"] = "FROM node:20-alpine\nWORKDIR /app\nCOPY . .\nRUN npm install\nCMD [\"npm\", \"start\"]\n"
    return name, files


def tree_text(paths: list[str]) -> str:
    lines, seen = [], set()
    for p in sorted(paths):
        parts = p.split("/")
        for i in range(len(parts) - 1):
            d = "/".join(parts[: i + 1])
            if d not in seen:
                seen.add(d)
                lines.append("  " * i + parts[i] + "/")
        lines.append("  " * (len(parts) - 1) + parts[-1])
    return "\n".join(lines)


def project_input(name: str, files: dict[str, str]) -> str:
    out = [f"Project: {name}", "", "File tree:", "```text", tree_text(list(files)), "```", ""]
    for path in sorted(files):
        ext = path.rsplit(".", 1)[-1]
        fence = {"py": "python", "js": "javascript", "ts": "typescript", "java": "java", "json": "json", "xml": "xml", "txt": "text"}.get(ext, "text")
        out += [f"### {path}", f"```{fence}", files[path].rstrip("\n") or "# (empty file)", "```", ""]
    return "\n".join(out)


def analyze_files(name: str, files: dict[str, str]) -> tuple[dict, Path]:
    tmp = Path(tempfile.mkdtemp(prefix="codedoc_")) / name
    for path, content in files.items():
        dest = tmp / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    return CodeAnalyzer().analyze(tmp), tmp


def project_examples(rng: random.Random, rejected: Counter, n_readme: int, n_arch: int) -> list[dict]:
    out = []
    counts = {"readme_generation": 0, "architecture_explanation": 0}
    targets = {"readme_generation": n_readme, "architecture_explanation": n_arch}
    clusters: dict[str, list[dict]] = {}
    for r in API.RESOURCES:
        clusters.setdefault(RES_CLUSTERS[r["name"]], []).append(r)
    attempts = 0
    while any(counts[t] < targets[t] for t in counts) and attempts < 2000:
        attempts += 1
        task = "readme_generation" if counts["readme_generation"] < targets["readme_generation"] and (rng.random() < 0.5 or counts["architecture_explanation"] >= targets["architecture_explanation"]) else "architecture_explanation"
        fw = rng.choice(FRAMEWORKS)
        cluster = rng.choice(list(clusters))
        resources = rng.sample(clusters[cluster], k=rng.choice([1, 2]))
        layout = "flat" if fw == "django" else rng.choice(list(LAYOUTS) if fw in {"fastapi", "flask", "express", "express_ts"} else ["layered"])
        extras = {e for e in ("tests", "docker") if rng.random() < 0.4}
        name, files = build_project(rng, fw, resources, layout, extras)
        inp = project_input(name, files)
        if len(inp) > MAX_INPUT_CHARS:
            rejected["project:too_large"] += 1
            continue
        analysis, tmp = analyze_files(name, files)
        try:
            if analysis["errors"]:
                rejected["project:parse"] += 1
                continue
            lang, framework = API.FRAMEWORK_META[fw]
            n_files = len(files)
            diff = "easy" if n_files <= 4 else "medium" if n_files <= 8 else "hard"
            groups = [cluster]
            if task == "readme_generation":
                desc = f"{framework} {('service' if lang != 'java' else 'application')} exposing a REST API for " + " and ".join(r["plural"] for r in resources) + "."
                output = generate_readme(analysis, description=desc, sources=files)
                facts = {"kind": "readme", "endpoints": [f"{e['method']} {e['path']}" for e in analysis["endpoints"]],
                         **detect_run_commands(analysis, files), "languages": analysis["languages"]}
            else:
                arch = build_architecture(analysis["modules"], analysis["dependencies"], analysis["endpoints"])
                intro = f"This {framework} project follows {LAYOUTS[layout]}.\n\n"
                output = arch["explanation"].replace("# Architecture\n\n", "# Architecture\n\n" + intro, 1)
                facts = {"kind": "architecture", "layers": arch["layers"], "entry_points": arch["entry_points"],
                         "edges": [[e["source"], e["target"]] for e in arch["edges"]]}
            out.append(ex(task, lang, framework, rng.choice(INSTRUCTIONS[task]).format(framework=framework), inp, output, diff, "synthetic",
                          groups, facts, "template_description+static_analysis"))
            counts[task] += 1
        finally:
            shutil.rmtree(tmp.parent, ignore_errors=True)
    return out


def real_project_examples(rng: random.Random, rejected: Counter) -> list[dict]:
    out = []
    for p in real_projects():
        if p.get("license") not in ALLOWED_LICENSES:
            continue
        files: dict[str, str] = {}
        budget = MAX_INPUT_CHARS - 600
        for f in sorted(p["source_files"], key=lambda x: len(x["code"])):
            if f.get("language", "").lower() not in {"python", "javascript"}:
                continue
            if sum(len(v) + len(k) + 30 for k, v in files.items()) + len(f["code"]) > budget:
                continue
            files[f["file_path"]] = f["code"]
        if len(files) < 2:
            rejected["real_project:too_large"] += 1
            continue
        name = p["project_name"]
        analysis, tmp = analyze_files(name, files)
        try:
            prov = {"repo": p["repo"], "commit": p.get("commit"), "files": sorted(files)}
            inp = project_input(name, files)
            lang = "python" if p["language"].lower() == "python" else "javascript"
            readme = generate_readme(analysis, sources=files)
            out.append(ex("readme_generation", lang, p.get("framework"), rng.choice(INSTRUCTIONS["readme_generation"]).format(framework=p.get("framework") or lang),
                          inp, readme, "hard", "github", [f"repo:{p['repo']}"],
                          {"kind": "readme", "endpoints": [f"{e['method']} {e['path']}" for e in analysis["endpoints"]],
                           **detect_run_commands(analysis, files), "languages": analysis["languages"]},
                          "static_analysis", license=p["license"], provenance=prov))
            arch = build_architecture(analysis["modules"], analysis["dependencies"], analysis["endpoints"])
            out.append(ex("architecture_explanation", lang, p.get("framework"), rng.choice(INSTRUCTIONS["architecture_explanation"]).format(framework=p.get("framework") or lang),
                          inp, arch["explanation"], "hard", "github", [f"repo:{p['repo']}"],
                          {"kind": "architecture", "layers": arch["layers"], "entry_points": arch["entry_points"],
                           "edges": [[e["source"], e["target"]] for e in arch["edges"]]},
                          "static_analysis", license=p["license"], provenance=prov))
        finally:
            shutil.rmtree(tmp.parent, ignore_errors=True)
    return out


# ============================================================ drift

RENAMES = {"price": "unit_price", "quantity": "qty", "text": "content", "values": "numbers", "items": "elements", "amount": "value",
           "value": "number", "seconds": "duration", "number": "num", "name": "label", "query": "raw_query", "path": "route"}
WRONG_TYPE = {"str": "int", "int": "str", "float": "str", "bool": "int", "list[str]": "dict", "list[int]": "str", "list[float]": "int",
              "dict[str, int]": "list", "dict[str, str]": "list", "dict[str, float]": "list"}


def drift_json(issues: list[dict]) -> str:
    keep = [{"type": i["type"], "severity": i["severity"], "element": i["element"], "message": i["message"],
             **({"expected": i["expected"]} if i.get("expected") else {}), **({"found": i["found"]} if i.get("found") else {}),
             **({"suggestion": i["suggestion"]} if i.get("suggestion") else {})} for i in issues]
    return json.dumps({"status": "drift" if keep else "coherent", "issue_count": len(keep), "issues": keep}, indent=2, ensure_ascii=False)


def mutated_docstring(spec: dict, lang: str, mutation: str, rng: random.Random) -> tuple[str | None, dict | None, set[str]]:
    """Return (doc_override text, rename map, expected issue types)."""
    params = spec["params"]
    names = [p[0] for p in params]
    raises = exc_for(spec["raises"], lang)
    style_py = lang == "python"

    def p_line(pname: str, ptype: str, desc: str) -> str:
        if style_py:
            return f"    {pname} ({ptype}): {desc}"
        if lang == "java":
            return f"@param {pname} {desc}"
        return f"@param {{{ptype}}} {pname} {desc}"

    def tconv(t: str) -> str:
        return type_for(t, "python" if style_py else "typescript") or t

    plines = [(ident(p[0], lang), tconv(p[1]), fill(p[2], lang, names)) for p in params]
    rtype = spec["returns"][0]
    rename = None
    expected: set[str] = set()
    if mutation == "renamed_parameter":
        cand = [p[0] for p in params if p[0] in RENAMES and RENAMES[p[0]] not in names]
        if not cand:
            return None, None, set()
        old = cand[0]
        rename = {old: RENAMES[old]}
        expected = {"obsolete_parameter", "missing_parameter"}
    elif mutation == "missing_parameter":
        if len(params) < 2:
            return None, None, set()
        drop = rng.randrange(len(plines))
        plines = [p for i, p in enumerate(plines) if i != drop]
        expected = {"missing_parameter"}
    elif mutation == "type_mismatch":
        if lang == "java":
            return None, None, set()
        idx = next((i for i, p in enumerate(params) if p[1] in WRONG_TYPE), None)
        if idx is None:
            return None, None, set()
        name, _, desc = plines[idx]
        plines[idx] = (name, tconv(WRONG_TYPE[params[idx][1]]), desc)
        expected = {"type_mismatch"}
    elif mutation == "return_mismatch":
        if lang == "java" or rtype not in WRONG_TYPE and rtype != "None":
            return None, None, set()
        expected = {"return_mismatch"}
    elif mutation == "extra_parameter":
        plines = plines + [(ident("timeout", lang), tconv("float"), "Maximum waiting time in seconds.")]
        if "timeout" in names:
            return None, None, set()
        expected = {"obsolete_parameter"}
    lines = [spec["summary"]]
    if style_py:
        if plines:
            lines += ["", "Args:"] + [p_line(*p) for p in plines]
        if mutation == "return_mismatch":
            wrong = "int" if rtype == "None" else tconv(WRONG_TYPE[rtype])
            lines += ["", "Returns:", f"    {wrong}: The computed result."]
        elif rtype != "None":
            lines += ["", "Returns:", f"    {tconv(rtype)}: {fill(spec['returns'][1], lang, names)}"]
        if raises:
            lines += ["", "Raises:"] + [f"    {e}: {fill(d, lang, names)}" for e, d in raises]
    else:
        lines += [p_line(*p) for p in plines]
        if mutation == "return_mismatch":
            wrong = "number" if rtype == "None" else tconv(WRONG_TYPE[rtype])
            lines.append(f"@returns {{{wrong}}} The computed result.")
        elif rtype != "None":
            lines.append(f"@{'return' if lang == 'java' else 'returns'} {'' if lang == 'java' else '{' + tconv(rtype) + '} '}{fill(spec['returns'][1], lang, names)}")
    return "\n".join(lines), rename, expected


def drift_examples(rng: random.Random, rejected: Counter, n_target: int) -> list[dict]:
    out = []
    mutations = ["coherent", "renamed_parameter", "missing_parameter", "type_mismatch", "return_mismatch", "extra_parameter", "undocumented"]
    n_func = int(n_target * 0.6)
    attempts = 0
    while len(out) < n_func and attempts < n_func * 10:
        attempts += 1
        spec = rng.choice(FUNCTIONS)
        lang = rng.choice(["python", "python", "typescript", "javascript", "java"])
        if ("javascript" if lang == "typescript" else lang) not in spec["impl"]:
            continue
        mutation = rng.choice(mutations)
        if mutation == "coherent":
            code, expected = render_function(spec, lang, "full"), set()
        elif mutation == "undocumented":
            code, expected = render_function(spec, lang, "none"), {"undocumented_function"}
        else:
            doc, rename, expected = mutated_docstring(spec, lang, mutation, rng)
            if doc is None:
                continue
            code = render_function(spec, lang, "full", doc_override=doc, rename=rename)
        mod = analyze_source(code, f"snippet.{EXT[lang]}", lang)
        fn = pick_fn(mod, ident(spec["name"], lang))
        if mod.parse_error or fn is None:
            rejected["drift:parse"] += 1
            continue
        issues = detect_function_drift(fn, lang, f"snippet.{EXT[lang]}")
        if {i["type"] for i in issues} != expected:
            rejected["drift:detector_mismatch"] += 1
            continue
        key = (spec["name"], lang, mutation)
        if any(o["facts"].get("key") == list(key) for o in out):
            continue
        diff = "easy" if mutation in {"coherent", "undocumented"} else "hard" if len(expected) > 1 else "medium"
        out.append(ex("drift_detection", lang, None, rng.choice(INSTRUCTIONS["drift_detection_function"]).format(lang=lang), code, drift_json(issues), diff,
                      "synthetic", [f"spec:fn:{spec['name']}"], {"kind": "drift", "status": "drift" if issues else "coherent",
                                                                  "issue_types": sorted({i["type"] for i in issues}), "elements": [i["element"] for i in issues],
                                                                  "mutation": mutation, "key": list(key)}, "authored_mutation+drift_detector"))
    readme_mut = ["coherent", "missing_endpoint", "removed_endpoint", "http_method_mismatch", "outdated_reference"]
    attempts = 0
    while len(out) < n_target and attempts < n_target * 10:
        attempts += 1
        res = rng.choice(API.RESOURCES)
        fw = rng.choice(["fastapi", "flask", "express", "spring"])
        ops = sorted(rng.sample(API.ops_for(res), k=rng.choice([2, 3, 4])), key=API.OPS.index)
        code = API.render(fw, res, ops, False, False)
        eps = analyze_api(fw, code, res)
        if check_endpoints(eps, res, ops, fw, False):
            rejected["drift_readme:api_mismatch"] += 1
            continue
        mutation = rng.choice(readme_mut)
        listed = [(e["method"], e["path"], e["handler"]) for e in eps]
        expected: set[str] = set()
        extra_lines = []
        if mutation == "missing_endpoint":
            if len(listed) < 2:
                continue
            listed.pop(rng.randrange(len(listed)))
            expected = {"missing_endpoint"}
        elif mutation == "removed_endpoint":
            listed.append(("DELETE", f"/{res['plural']}/legacy/purge", "purge_legacy"))
            expected = {"removed_endpoint"}
        elif mutation == "http_method_mismatch":
            i = rng.randrange(len(listed))
            m, pth, h = listed[i]
            other = {"GET": "POST", "POST": "PUT", "PUT": "PATCH", "DELETE": "POST"}[m]
            if any(x[0] == other and x[1] == pth for x in listed) or any(e["method"] == other and e["path"] == pth for e in eps):
                continue
            listed[i] = (other, pth, h)
            expected = {"http_method_mismatch"}
        elif mutation == "outdated_reference":
            extra_lines.append(f"Business rules are implemented in `{res['name']}_rules.py` (see `recalculate_{res['plural']}()`).")
            expected = {"outdated_readme"}
        readme = "\n".join([f"# {pascal(res['plural'])} API", "", "## Endpoints", ""] + [f"- `{m} {p}` — {h}" for m, p, h in listed] + ([""] + extra_lines if extra_lines else [])) + "\n"
        lang, framework = API.FRAMEWORK_META[fw]
        label = next(iter(api_sources(fw, code, res)))
        modules = [analyze_source(code, label, lang).to_dict()]
        analysis_stub = {"files": [{"path": label}], "modules": modules}
        issues = detect_endpoint_doc_drift(eps, readme, "README.md") + detect_readme_references(readme, analysis_stub, "README.md")
        if {i["type"] for i in issues} != expected:
            rejected["drift_readme:detector_mismatch"] += 1
            continue
        inp = f"### Code (`{label}`)\n```{FENCE[lang]}\n{code.rstrip()}\n```\n\n### README.md\n```markdown\n{readme.rstrip()}\n```\n"
        out.append(ex("drift_detection", lang, framework, rng.choice(INSTRUCTIONS["drift_detection_readme"]).format(framework=framework), inp, drift_json(issues),
                      "medium" if mutation != "coherent" else "easy", "synthetic", [RES_CLUSTERS[res["name"]]],
                      {"kind": "drift", "status": "drift" if issues else "coherent", "issue_types": sorted({i["type"] for i in issues}),
                       "elements": [i["element"] for i in issues], "mutation": mutation}, "authored_mutation+drift_detector"))
    return out


# ============================================================ main

def generate(seed: int = 42) -> tuple[list[dict], Counter]:
    rng = random.Random(seed)
    rejected: Counter = Counter()
    real_fn = real_function_examples(rng, rejected)
    synth_fn = function_examples(rng, rejected)
    rng.shuffle(synth_fn)
    functions = real_fn + synth_fn[: max(0, TARGETS["function_documentation"] - len(real_fn))]
    real_mc = real_module_and_class_examples(rng, rejected)
    classes = class_examples(rng, rejected)
    n_mod = max(0, TARGETS["class_module_documentation"] - len(real_mc) - len(classes))
    modules = synthetic_module_examples(rng, rejected, n_mod)
    apis = api_examples(rng, rejected, TARGETS["api_documentation"])
    real_proj = real_project_examples(rng, rejected)
    n_readme = TARGETS["readme_generation"] - sum(1 for e in real_proj if e["task_type"] == "readme_generation")
    n_arch = TARGETS["architecture_explanation"] - sum(1 for e in real_proj if e["task_type"] == "architecture_explanation")
    projects = project_examples(rng, rejected, n_readme, n_arch)
    drift = drift_examples(rng, rejected, TARGETS["drift_detection"])
    examples = functions + real_mc + classes + modules + apis + real_proj + projects + drift
    for i, e in enumerate(examples, 1):
        e["id"] = f"DOC{i:05d}"
    return examples, rejected


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--output", type=Path, default=OUT_FILE)
    args = ap.parse_args()
    main_with(args.seed, args.output)


def main_with(seed: int = 42, output: Path = OUT_FILE) -> None:
    examples, rejected = generate(seed)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as fh:
        for e in examples:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    summary = {"total": len(examples), "by_task": Counter(e["task_type"] for e in examples),
               "by_source": Counter(e["source"] for e in examples), "rejected_during_generation": dict(rejected)}
    (RAW_DIR / "generation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
