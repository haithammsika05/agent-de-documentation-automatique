"""AI evaluation: compares documentation produced by three modes on the held-out test split.

Modes
-----
* ``static``    — DocuAgent static analysis only (no LLM).  The dataset references were themselves built from the
  static analyzer, so its *fact* scores mostly measure pipeline consistency; its ROUGE-L shows how much of the
  reference prose (descriptions) is missing without an LLM.
* ``ollama_base`` — the base model served by Ollama (e.g. qwen2.5-coder:7b) prompted with instruction + input.
* ``finetuned``   — the fine-tuned model registered in Ollama.  Only evaluated when that model really exists in
  Ollama; otherwise the mode is reported as ``not_run`` with the reason — never with invented numbers.

Metrics (per example, then averaged per task and mode)
------------------------------------------------------
* function: parameter-name precision/recall/F1, parameter-type accuracy, return-type exact match, raises F1
* class: documented-method F1;  api: endpoint (method+path) F1, status-code F1, path-parameter exact match
* readme: endpoint F1;  architecture: invented-file rate;  drift: JSON validity, status accuracy, issue-type P/R/F1
* every Markdown answer: format validity, hallucinated-symbol rate, ROUGE-L F1 against the reference

Text-overlap metrics (ROUGE-L) are reported for information only: they are not proof of technical correctness.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import tempfile
import threading
import time
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.analyzers.engine import CodeAnalyzer, analyze_source, endpoints_for_sources
from app.core.config import get_settings
from app.generators.architecture import build_architecture
from app.generators.markdown import (has_valid_markdown_structure, parse_class_doc, parse_endpoint_doc, parse_function_doc,
                                     render_class_doc, render_endpoint_doc, render_function_doc, render_module_doc)
from app.generators.readme import generate_readme
from app.services.drift_detector import (detect_endpoint_doc_drift, detect_function_drift, detect_module_drift,
                                         detect_readme_references, norm_type)
from app.services.ollama_service import OllamaError, OllamaService

MODES = ("static", "ollama_base", "finetuned")
EXT = {"python": "py", "javascript": "js", "typescript": "ts", "java": "java"}
SYSTEM_PROMPT = ("You are DocuAgent, an assistant specialised in technical documentation of source code. "
                 "Document only what is visible in the code; write 'unknown' when a fact cannot be deduced.")


def eval_dir() -> Path:
    d = get_settings().dataset_dir / "evaluation"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------ small metric helpers

def prf(pred: set, gold: set) -> dict[str, float]:
    if not pred and not gold:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    tp = len(pred & gold)
    p = tp / len(pred) if pred else 0.0
    r = tp / len(gold) if gold else 0.0
    return {"precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0}


def rouge_l(pred: str, ref: str) -> float | None:
    try:
        from rouge_score import rouge_scorer
    except ImportError:
        return None
    return rouge_scorer.RougeScorer(["rougeL"], use_stemmer=False).score(ref, pred)["rougeL"].fmeasure


def heading_symbols(md: str) -> list[str]:
    out = []
    for m in re.finditer(r"^#{1,6}\s*(?:Class |Interface |Enum |Record |Module )?`([^`]+)`", md, re.M):
        sym = m.group(1).strip()
        if re.match(r"^[A-Z]+\s+/", sym) or "/" in sym or re.search(r"\.(py|js|jsx|ts|tsx|java)$", sym):
            continue
        out.append(sym.split(".")[-1])
    return out


def hallucination_rate(md: str, source: str) -> float | None:
    syms = heading_symbols(md)
    if not syms:
        return None
    words = set(re.findall(r"[A-Za-z_$][\w$]*", source))
    return sum(s not in words for s in syms) / len(syms)


def parse_project_input(text: str) -> tuple[str, dict[str, str]]:
    name = re.search(r"^Project:\s*(.+)$", text, re.M)
    files = {m.group(1): m.group(2) + "\n" for m in re.finditer(r"^### (\S+)\n```[\w-]*\n(.*?)\n```$", text, re.M | re.S)}
    return (name.group(1).strip() if name else "project"), files


def analyze_files(name: str, files: dict[str, str]) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="docuagent_eval_"))
    try:
        root = tmp / re.sub(r"[^\w.-]", "_", name)
        for path, content in files.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")
        return CodeAnalyzer().analyze(root)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def api_sources(r: dict) -> dict[str, str]:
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
    return {src.group(1) if src else f"api.{EXT[r['language']]}": text}


def drift_inputs(r: dict) -> tuple[str | None, str, str | None]:
    readme = re.search(r"### README\.md\n```markdown\n(.*?)\n```", r["input"], re.S)
    code = re.search(r"### Code \(`([^`]+)`\)\n```\w*\n(.*?)\n```", r["input"], re.S)
    if readme and code:
        return code.group(1), code.group(2) + "\n", readme.group(1) + "\n"
    return None, r["input"], None


def drift_json(issues: list[dict]) -> str:
    keep = [{"type": i["type"], "severity": i["severity"], "element": i["element"], "message": i["message"]} for i in issues]
    return json.dumps({"status": "drift" if keep else "coherent", "issue_count": len(keep), "issues": keep}, indent=2)


def parse_json_answer(text: str) -> dict | None:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            return None
        try:
            d = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None
    return d if isinstance(d, dict) else None


# ------------------------------------------------------------------ static predictions

def static_prediction(r: dict) -> str:
    lang, task = r["language"], r["task_type"]
    if task in {"function_documentation", "class_documentation", "module_documentation"}:
        path = (r.get("facts") or {}).get("path") or f"snippet.{EXT[lang]}"
        mod = analyze_source(r["input"], path, lang)
        if mod.parse_error:
            return ""
        md = mod.to_dict()
        if task == "function_documentation":
            name = (r.get("facts") or {}).get("name")
            fns = md["functions"] + [m for c in md["classes"] for m in c["methods"]]
            fn = next((f for f in fns if f["name"] == name), fns[0] if fns else None)
            if fn and not fn["is_method"] and fn["params"] and fn["params"][0]["name"] in {"self", "cls"}:
                fn = {**fn, "params": fn["params"][1:]}  # method extracted from its class: receiver is implicit
            return render_function_doc(fn, lang) if fn else ""
        if task == "class_documentation":
            name = (r.get("facts") or {}).get("name")
            cls = next((c for c in md["classes"] if c["name"] == name), md["classes"][0] if md["classes"] else None)
            if not cls:
                return ""
            return "\n".join([render_class_doc(cls, lang)] + [render_function_doc(m, lang, heading_level=3) for m in cls["methods"]])
        return "\n".join([render_module_doc(md, include_details=False)] + [render_function_doc(f, lang) for f in md["functions"]])
    if task == "api_documentation":
        sources = api_sources(r)
        mods = [analyze_source(s, p, lang) for p, s in sources.items()]
        eps = [asdict(e) for e in endpoints_for_sources(mods, sources)]
        return "\n".join(render_endpoint_doc(e) for e in eps)
    if task in {"readme_generation", "architecture_explanation"}:
        name, files = parse_project_input(r["input"])
        a = analyze_files(name, files)
        if task == "readme_generation":
            return generate_readme(a, sources=files)
        return build_architecture(a["modules"], a["dependencies"], a["endpoints"])["explanation"]
    if task == "drift_detection":
        label, code, readme = drift_inputs(r)
        if readme is not None:
            mod = analyze_source(code, label, lang)
            eps = [asdict(e) for e in endpoints_for_sources([mod], {label: code})]
            stub = {"files": [{"path": label}], "modules": [mod.to_dict()]}
            return drift_json(detect_endpoint_doc_drift(eps, readme, "README.md") + detect_readme_references(readme, stub, "README.md"))
        mod = analyze_source(code, f"snippet.{EXT[lang]}", lang)
        md = mod.to_dict()
        fns = md["functions"] + [m for c in md["classes"] for m in c["methods"] if m["name"] not in {"__init__", "constructor"}]
        key = ((r.get("facts") or {}).get("key") or [""])[0].lower().replace("_", "")
        fn = next((f for f in fns if f["name"].lower().replace("_", "") == key), fns[0] if fns else None)
        return drift_json(detect_function_drift(fn, lang) if fn else detect_module_drift(md))
    return ""


# ------------------------------------------------------------------ scoring

def score(r: dict, pred: str) -> dict[str, Any]:
    task, ref = r["task_type"], r["output"]
    m: dict[str, Any] = {}
    if task == "drift_detection":
        g, p = parse_json_answer(ref) or {}, parse_json_answer(pred)
        m["json_valid"] = float(p is not None)
        p = p or {}
        gt = {i.get("type") for i in g.get("issues", [])}
        pt = {i.get("type") for i in p.get("issues", []) if isinstance(i, dict)}
        m["status_accuracy"] = float(p.get("status") == g.get("status"))
        m.update({f"issue_{k}": v for k, v in prf(pt, gt).items()})
        return m
    m["format_valid"] = float(has_valid_markdown_structure(pred)) if pred else 0.0
    hr = hallucination_rate(pred, r["input"])
    if hr is not None:
        m["hallucination_rate"] = hr
    rl = rouge_l(pred, ref)
    if rl is not None:
        m["rouge_l"] = rl
    if task == "function_documentation":
        g, p = parse_function_doc(ref), parse_function_doc(pred)
        gn = [x["name"].lstrip("*") for x in g["params"]]
        pn = [x["name"].lstrip("*") for x in p["params"]]
        m.update({f"param_{k}": v for k, v in prf(set(pn), set(gn)).items()})
        gtypes = {x["name"].lstrip("*"): x["type"] for x in g["params"]}
        matched = [x for x in p["params"] if x["name"].lstrip("*") in gtypes]
        if gtypes:
            m["param_type_accuracy"] = sum(norm_type(x["type"].replace("\\|", "|")) == norm_type(gtypes[x["name"].lstrip("*")].replace("\\|", "|"))
                                           for x in matched) / len(gtypes)
        m["return_type_em"] = float(norm_type((p["returns"] or "").replace("\\|", "|")) == norm_type((g["returns"] or "").replace("\\|", "|")))
        m["raises_f1"] = prf(set(p["raises"]), set(g["raises"]))["f1"]
    elif task == "class_documentation":
        g, p = parse_class_doc(ref), parse_class_doc(pred)
        m["method_f1"] = prf(set(p["methods"]), set(g["methods"]))["f1"]
    elif task == "api_documentation":
        def eps(md: str) -> dict:
            out = {}
            for sec in re.split(r"(?m)^(?=## `[A-Z]+ /)", md):
                d = parse_endpoint_doc(sec)
                if d["method"]:
                    out[(d["method"], d["path"])] = d
            return out
        g, p = eps(ref), eps(pred)
        m.update({f"endpoint_{k}": v for k, v in prf(set(p), set(g)).items()})
        common = set(g) & set(p)
        if common:
            m["status_f1"] = sum(prf(set(p[k]["statuses"]), set(g[k]["statuses"]))["f1"] for k in common) / len(common)
            m["path_params_em"] = sum(p[k]["path_params"] == g[k]["path_params"] for k in common) / len(common)
    elif task == "readme_generation":
        rx = r"`(GET|POST|PUT|PATCH|DELETE)`\s*\|\s*`([^`]+)`"
        m["endpoint_f1"] = prf(set(re.findall(rx, pred)), set(re.findall(rx, ref)))["f1"]
    elif task == "architecture_explanation":
        _, files = parse_project_input(r["input"])
        paths = re.findall(r"`([\w./-]+\.(?:py|js|ts|tsx|java))`", pred)
        if paths:
            m["invented_file_rate"] = sum(x not in files for x in paths) / len(paths)
    return m


# ------------------------------------------------------------------ runner

class EvaluationRunner:
    """Runs one evaluation at a time in a background thread; state is polled by the API."""

    def __init__(self) -> None:
        self.state: dict[str, Any] = {"running": False}
        self._lock = threading.Lock()

    def start(self, modes: list[str], limit: int | None, ollama_url: str, base_model: str, finetuned_model: str,
              seed: int = 42) -> dict:
        with self._lock:
            if self.state.get("running"):
                raise RuntimeError("An evaluation is already running.")
            self.state = {"running": True, "started_at": _now(), "modes": modes, "progress": 0, "total": 0, "current": None}
        threading.Thread(target=self._run, args=(modes, limit, ollama_url, base_model, finetuned_model, seed), daemon=True).start()
        return self.state

    def _run(self, *args) -> None:
        try:
            result = run_evaluation(*args, progress=self._progress)
            self.state.update(running=False, finished_at=_now(), error=None, result_file=result["file"])
        except Exception as exc:  # reported to the UI, never swallowed
            self.state.update(running=False, finished_at=_now(), error=f"{type(exc).__name__}: {exc}")

    def _progress(self, done: int, total: int, current: str) -> None:
        self.state.update(progress=done, total=total, current=current)


runner = EvaluationRunner()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_test_split() -> list[dict]:
    path = get_settings().dataset_dir / "splits" / "test.jsonl"
    if not path.exists():
        raise FileNotFoundError("dataset/splits/test.jsonl not found — run the dataset pipeline first.")
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def sample(rows: list[dict], limit: int | None, seed: int) -> list[dict]:
    if not limit or limit >= len(rows):
        return rows
    by_task: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_task[r["task_type"]].append(r)
    rng = random.Random(seed)
    out, tasks = [], sorted(by_task)
    per = max(1, limit // len(tasks))
    for t in tasks:
        out += rng.sample(by_task[t], min(per, len(by_task[t])))
    return out[:limit]


def aggregate(per_example: list[dict]) -> dict:
    agg: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for e in per_example:
        for k, v in e["metrics"].items():
            agg[e["task_type"]][k].append(v)
            agg["_all"][k].append(v)
    return {t: {k: round(sum(v) / len(v), 4) for k, v in ms.items()} | {"n": len([e for e in per_example if t == "_all" or e["task_type"] == t])}
            for t, ms in agg.items()}


def run_evaluation(modes: list[str], limit: int | None, ollama_url: str, base_model: str, finetuned_model: str,
                   seed: int = 42, progress: Callable[[int, int, str], None] | None = None) -> dict:
    rows = sample(load_test_split(), limit, seed)
    svc = OllamaService(base_url=ollama_url)
    report: dict[str, Any] = {"created_at": _now(), "test_examples": len(rows), "limit": limit, "seed": seed, "modes": {}}
    available: set[str] = set()
    status = svc.status()
    if status["reachable"]:
        try:
            available = {m["name"] for m in svc.list_models()}
        except OllamaError:
            pass
    total = len(rows) * len(modes)
    done = 0
    predictions = []
    for mode in modes:
        model = {"ollama_base": base_model, "finetuned": finetuned_model}.get(mode)
        if mode != "static":
            if not status["reachable"]:
                report["modes"][mode] = {"status": "not_run", "reason": f"Ollama not reachable at {ollama_url}."}
                done += len(rows)
                continue
            if model not in available and f"{model}:latest" not in available:
                reason = (f"Model '{model}' is not installed in Ollama." +
                          (" No fine-tuned model exists yet: training has not been run on a GPU machine." if mode == "finetuned" else
                           f" Run: ollama pull {model}"))
                report["modes"][mode] = {"status": "not_run", "reason": reason, "model": model}
                done += len(rows)
                continue
        per_example, errors, latency = [], 0, []
        for r in rows:
            started = time.perf_counter()
            try:
                if mode == "static":
                    pred = static_prediction(r)
                else:
                    res = svc.generate(model, f"{r['instruction']}\n\n{r['input']}", system=SYSTEM_PROMPT,
                                       json_mode=r["task_type"] == "drift_detection", num_predict=2048)
                    pred = res.text
            except Exception as exc:
                errors += 1
                pred = ""
                predictions.append({"id": r["id"], "mode": mode, "error": str(exc)})
            latency.append((time.perf_counter() - started) * 1000)
            per_example.append({"id": r["id"], "task_type": r["task_type"], "metrics": score(r, pred)})
            predictions.append({"id": r["id"], "mode": mode, "task_type": r["task_type"], "prediction": pred})
            done += 1
            if progress:
                progress(done, total, f"{mode}: {r['id']}")
        report["modes"][mode] = {"status": "completed", "model": model, "errors": errors,
                                 "mean_latency_ms": round(sum(latency) / len(latency), 1) if latency else None,
                                 "metrics": aggregate(per_example)}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    out = eval_dir() / f"results_{stamp}.json"
    report["file"] = out.name
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (eval_dir() / "latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (eval_dir() / f"predictions_{stamp}.jsonl").write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in predictions), encoding="utf-8")
    (eval_dir() / "final_report.md").write_text(render_report(report), encoding="utf-8")
    write_human_sheet(rows, predictions)
    return report


def render_report(rep: dict) -> str:
    lines = ["# DocuAgent — AI evaluation report", "", f"_Run {rep['created_at']} on {rep['test_examples']} examples of the "
             "held-out test split (never seen in training)._", "", "## Modes", "", "| Mode | Status | Model | Mean latency (ms) | Errors |",
             "|---|---|---|---:|---:|"]
    for mode, d in rep["modes"].items():
        lines.append(f"| {mode} | {d['status']} | {d.get('model') or '—'} | {d.get('mean_latency_ms') or '—'} | {d.get('errors', '—')} |")
    for mode, d in rep["modes"].items():
        if d["status"] != "completed":
            lines += ["", f"**{mode}** not evaluated: {d['reason']}"]
    done = {m: d for m, d in rep["modes"].items() if d["status"] == "completed"}
    if done:
        tasks = sorted({t for d in done.values() for t in d["metrics"] if t != "_all"})
        for t in tasks + ["_all"]:
            keys = sorted({k for d in done.values() for k in d["metrics"].get(t, {}) if k != "n"})
            if not keys:
                continue
            lines += ["", f"## {'All tasks' if t == '_all' else t}", "", "| Metric | " + " | ".join(done) + " |",
                      "|---|" + "---:|" * len(done)]
            for k in keys:
                lines.append(f"| {k} | " + " | ".join(str(d["metrics"].get(t, {}).get(k, "—")) for d in done.values()) + " |")
    lines += ["", "## Reading these numbers", "",
              "- Fact metrics (parameters, types, endpoints, status codes, drift types) are computed by parsing the answer and "
              "comparing with the reference built from static analysis.",
              "- The `static` mode shares its analyzer with the reference builder: its fact scores show consistency, and its lower "
              "ROUGE-L shows the missing descriptions — not a superiority of static analysis.",
              "- ROUGE-L measures text overlap only and is not proof of technical correctness.",
              "- Human evaluation: fill `human_evaluation.csv` (1–5 per criterion) and submit it from the AI Evaluation page."]
    return "\n".join(lines) + "\n"


def write_human_sheet(rows: list[dict], predictions: list[dict], n: int = 30) -> None:
    import csv

    preds = defaultdict(dict)
    for p in predictions:
        if "prediction" in p:
            preds[p["id"]][p["mode"]] = p["prediction"]
    path = eval_dir() / "human_evaluation.csv"
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "task_type", "mode", "accuracy_1_5", "completeness_1_5", "clarity_1_5", "no_hallucination_1_5", "comment"])
        for r in rows[:n]:
            for mode in preds.get(r["id"], {}):
                w.writerow([r["id"], r["task_type"], mode, "", "", "", "", ""])


def latest_report() -> dict | None:
    f = eval_dir() / "latest.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def list_reports() -> list[dict]:
    out = []
    for f in sorted(eval_dir().glob("results_*.json"), reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append({"file": f.name, "created_at": d.get("created_at"), "test_examples": d.get("test_examples"),
                        "modes": {m: v["status"] for m, v in d.get("modes", {}).items()}})
        except json.JSONDecodeError:
            continue
    return out


def save_human_ratings(ratings: list[dict]) -> dict:
    path = eval_dir() / "human_ratings.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        for r in ratings:
            fh.write(json.dumps({**r, "saved_at": _now()}, ensure_ascii=False) + "\n")
    return human_summary()


def human_summary() -> dict:
    path = eval_dir() / "human_ratings.jsonl"
    if not path.exists():
        return {"count": 0, "by_mode": {}}
    rows = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    by_mode: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        for k in ("accuracy", "completeness", "clarity", "no_hallucination"):
            if isinstance(r.get(k), (int, float)):
                by_mode[r.get("mode", "?")][k].append(float(r[k]))
    return {"count": len(rows), "by_mode": {m: {k: round(sum(v) / len(v), 2) for k, v in d.items()} for m, d in by_mode.items()}}
