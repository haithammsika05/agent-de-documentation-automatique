"""Build the DocGen training corpus: download, normalise, clean, deduplicate, split by repository, write JSONL.

    python -m training.docgen.prepare                    # all enabled sources
    python -m training.docgen.prepare --sources ast_corpus code2doc
    python -m training.docgen.prepare --limit 2000       # quick run (first N raw rows per source)

Outputs (``output.dir``, default data/docgen/): train.jsonl, validation.jsonl, test.jsonl, dataset_report.json, and
a human-readable report in reports/docgen_dataset_report.md.  Every number in the reports is computed here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import statistics
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path
from typing import Any, Iterable, Iterator

import yaml

from training.docgen import ast_features as A
from training.docgen import docstrings as D
from training.docgen.sources import ADAPTERS, SourceUnavailable, repo_group
from training.scripts.common import ROOT, now, read_json, resolve, write_json

CONFIG_FILE = Path(__file__).with_name("config.yaml")
SPLITS = ("train", "validation", "test")


def load_config(path: Path | None = None) -> dict[str, Any]:
    return yaml.safe_load((path or CONFIG_FILE).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- per-record processing

_PP: dict[str, Any] = {}


def _init_worker(pp: dict[str, Any]) -> None:
    global _PP
    _PP = pp


def process_record(raw: dict[str, Any], pp: dict[str, Any] | None = None) -> tuple[dict[str, Any] | None, str, str | None]:
    """Return (record, status, dedup_hash).  ``status`` is "ok" or the rejection reason."""
    pp = pp or _PP
    if raw.get("language") not in pp["languages"]:
        return None, "excluded_incompatible_language", None
    code = raw.get("code")
    if not isinstance(code, str) or not code.strip():
        return None, "missing_code", None
    for text in (code, raw.get("docstring")):
        if isinstance(text, str):
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:  # lone surrogates: cannot be written as UTF-8 JSONL
                return None, "invalid_unicode", None
    if len(code) > 4 * pp["max_code_chars"]:
        return None, "code_too_long", None
    if isinstance(raw.get("docstring"), str) and len(raw["docstring"]) > 20000:
        return None, "doc_too_long", None
    code = A.normalize_code(code)
    try:
        tree = A.parse(code)
        node = A.main_definition(tree)
    except A.CodeError as exc:
        return None, ("no_function_or_class" if "no function" in str(exc) else "unparsable_code"), None
    import ast as _ast

    doc = _ast.get_docstring(node, clean=True) or raw.get("docstring")
    if not isinstance(doc, str) or not doc.strip():
        return None, "missing_docstring", None
    try:
        code = A.strip_docstrings(code)
        meta = A.analyze(code, raw.get("kind_hint"), pp["max_ast_tokens"])
    except A.CodeError:
        return None, "unparsable_code", None
    if code.count("\n") + 1 > pp["max_code_lines"] or len(code) > pp["max_code_chars"]:
        return None, "code_too_long", None
    if meta["trivial"]:
        return None, "trivial_code", None
    sig_names = [p["name"].lstrip("*") for p in meta["params"]]
    parsed = D.parse_docstring(doc, sig_names)
    issues = D.quality_issues(doc, parsed, pp["min_summary_words"])
    if issues:
        return None, issues[0], None
    target = D.render_target(parsed, pp["max_summary_words"], pp["max_item_words"])
    target_words = len(target.split())
    if target_words > pp["max_target_words"]:
        return None, "doc_too_long", None
    documented = {p["name"].lstrip("*") for p in parsed["params"]}
    record = {
        "id": hashlib.sha1(f"{raw['source']}|{raw['source_id']}".encode()).hexdigest()[:16],
        "source": raw["source"], "source_id": raw["source_id"], "original_split": raw.get("original_split"),
        "repo": raw.get("repo"), "repo_group": repo_group(raw["source"], raw.get("repo")), "path": raw.get("path"),
        "name": meta["name"], "language": "python", "kind": meta["kind"], "signature": meta["signature"],
        "code": code,
        "ast": {k: meta[k] for k in ("params", "returns_annotation", "returns_value", "is_generator", "is_async",
                                     "decorators", "bases", "methods", "raises", "calls", "loc", "ast_flat")},
        "ast_data_original": (raw.get("extra") or {}).get("ast_data_original"),
        "docstring_raw": doc,
        "doc": parsed,
        "input": A.build_input(meta, code, use_ast=True),
        "target": target,
        "quality": {
            "summary_words": len(parsed["summary"].split()), "target_words": target_words,
            "n_params_signature": len(sig_names), "n_params_documented": len(documented & set(sig_names)),
            "has_params": bool(parsed["params"]), "has_returns": bool(parsed["returns"]),
            "has_raises": bool(parsed["raises"]), "style": parsed["style"],
        },
        "license": pp["licenses"].get(raw["source"]),
    }
    try:  # escapes such as "\ud83d" in the source become lone surrogates once parsed by ``ast``
        json.dumps(record, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        return None, "invalid_unicode", None
    return record, "ok", A.canonical_hash(code)


def _work(raw: dict[str, Any]) -> tuple[dict[str, Any] | None, str, str | None, str | None]:
    try:
        rec, status, h = process_record(raw)
    except Exception:  # never let one malformed row stop the run; counted as a removal reason
        rec, status, h = None, "processing_error", None
    return rec, status, h, raw.get("language")


# --------------------------------------------------------------------------- split

def assign_splits(group_counts: dict[str, Counter], order: list[str], ratios: dict[str, float], seed: int) -> dict[str, str]:
    """Repository -> split.  Sources are handled in ``order``; within a source, the largest unassigned
    repositories go first to the split furthest below its target share (deterministic tie-break by hash)."""
    assign: dict[str, str] = {}

    def tie(g: str) -> str:
        return hashlib.sha1(f"{seed}|{g}".encode()).hexdigest()

    for src in order:
        groups = group_counts.get(src) or Counter()
        total = sum(groups.values())
        if not total:
            continue
        cur = {s: 0 for s in SPLITS}
        for g, n in groups.items():
            if g in assign:
                cur[assign[g]] += n
        for g in sorted((g for g in groups if g not in assign), key=lambda g: (-groups[g], tie(g))):
            s = max(SPLITS, key=lambda s: (ratios[s] * total - cur[s], -SPLITS.index(s)))
            assign[g] = s
            cur[s] += groups[g]
    return assign


# --------------------------------------------------------------------------- statistics

def _dist(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    v = sorted(values)
    return {"min": v[0], "mean": round(statistics.fmean(v), 2), "median": v[len(v) // 2],
            "p95": v[min(len(v) - 1, int(len(v) * 0.95))], "max": v[-1]}


class QualityStats:
    def __init__(self) -> None:
        self.target_words: list[int] = []
        self.summary_words: list[int] = []
        self.code_lines: list[int] = []
        self.coverage: list[float] = []
        self.c: Counter = Counter()

    def add(self, r: dict[str, Any]) -> None:
        q = r["quality"]
        self.c["n"] += 1
        self.target_words.append(q["target_words"])
        self.summary_words.append(q["summary_words"])
        self.code_lines.append(r["code"].count("\n") + 1)
        self.c["has_params"] += q["has_params"]
        self.c["has_returns"] += q["has_returns"]
        self.c["has_raises"] += q["has_raises"]
        self.c[f"style_{q['style']}"] += 1
        self.c[f"kind_{r['kind']}"] += 1
        if q["n_params_signature"]:
            self.coverage.append(q["n_params_documented"] / q["n_params_signature"])
        if r["ast"]["returns_value"]:
            self.c["returns_value"] += 1
            self.c["returns_value_and_documented"] += q["has_returns"]

    def summary(self) -> dict[str, Any]:
        n = max(self.c["n"], 1)
        return {
            "examples": self.c["n"],
            "target_words": _dist(self.target_words), "summary_words": _dist(self.summary_words),
            "code_lines": _dist(self.code_lines),
            "pct_with_params_section": round(100 * self.c["has_params"] / n, 2),
            "pct_with_returns_section": round(100 * self.c["has_returns"] / n, 2),
            "pct_with_raises_section": round(100 * self.c["has_raises"] / n, 2),
            "mean_param_coverage_pct": round(100 * statistics.fmean(self.coverage), 2) if self.coverage else None,
            "pct_returning_functions_with_returns_doc":
                round(100 * self.c["returns_value_and_documented"] / self.c["returns_value"], 2) if self.c["returns_value"] else None,
            "docstring_styles": {k[6:]: v for k, v in sorted(self.c.items()) if k.startswith("style_")},
            "kinds": {k[5:]: v for k, v in sorted(self.c.items()) if k.startswith("kind_")},
        }


# --------------------------------------------------------------------------- pipeline

def _limited(it: Iterable[dict], limit: int | None) -> Iterator[dict]:
    for i, r in enumerate(it):
        if limit is not None and i >= limit:
            return
        yield r


def provenance(cfg: dict, name: str) -> dict[str, Any]:
    s = cfg["sources"][name]
    folder = resolve(s["raw_dir"])
    files = sorted(p for p in folder.rglob("*") if p.is_file() and ".cache" not in p.parts) if folder.exists() else []
    info = {"hf_id": s.get("hf_id"), "revision": s.get("revision"), "license": s.get("license"),
            "raw_dir": s["raw_dir"], "files": [{"path": p.relative_to(folder).as_posix(), "bytes": p.stat().st_size}
                                               for p in files if p.suffix in (".json", ".parquet", ".csv")]}
    if name == "codesearchnet":
        man = read_json(folder / "download_manifest.json") or {}
        info["revision"] = man.get("revision")
        info["downloaded_at"] = man.get("downloaded_at")
    return info


def prepare(cfg: dict, sources: list[str] | None = None, limit: int | None = None, workers: int | None = None) -> dict:
    pp = dict(cfg["preprocessing"])
    pp["licenses"] = {k: v.get("license") for k, v in cfg["sources"].items()}
    order = [s for s in cfg["split"]["source_order"] if cfg["sources"].get(s, {}).get("enabled", True)
             and (sources is None or s in sources)]
    out_dir = resolve(cfg["output"]["dir"])
    work = out_dir / "work"
    work.mkdir(parents=True, exist_ok=True)
    workers = workers or int(pp.get("workers") or 1)

    seen: dict[str, str] = {}                     # dedup hash -> source that kept it
    raw_counts: Counter = Counter()
    reasons: dict[str, Counter] = defaultdict(Counter)
    lang_raw: dict[str, Counter] = defaultdict(Counter)
    group_counts: dict[str, Counter] = defaultdict(Counter)
    unavailable: dict[str, str] = {}
    started = time.perf_counter()

    pool = Pool(workers, initializer=_init_worker, initargs=(pp,)) if workers > 1 else None
    _init_worker(pp)
    try:
        for src in order:
            t0 = time.perf_counter()
            try:
                it = _limited(ADAPTERS[src](cfg["sources"][src]), limit)
                first = next(it, None)
            except SourceUnavailable as exc:
                unavailable[src] = str(exc)
                print(f"[{src}] unavailable: {exc}", file=sys.stderr)
                continue
            if first is None:
                unavailable[src] = "no rows"
                continue

            def stream():
                yield first
                yield from it

            mapper = pool.imap(_work, stream(), chunksize=128) if pool else map(_work, stream())
            with (work / f"{src}.jsonl").open("w", encoding="utf-8") as fh:
                for rec, status, h, lang in mapper:
                    raw_counts[src] += 1
                    lang_raw[src][lang or "unknown"] += 1
                    if raw_counts[src] % 25000 == 0:
                        print(f"[{src}] {raw_counts[src]} rows processed ({time.perf_counter() - t0:.0f}s)",
                              file=sys.stderr, flush=True)
                    if rec is None:
                        reasons[src][status] += 1
                        continue
                    try:
                        line = json.dumps(rec, ensure_ascii=False) + "\n"
                        line.encode("utf-8")
                    except (TypeError, ValueError, UnicodeEncodeError):
                        reasons[src]["processing_error"] += 1
                        continue
                    if h in seen:
                        reasons[src]["duplicate_within_source" if seen[h] == src else f"duplicate_of_{seen[h]}"] += 1
                        continue
                    seen[h] = src
                    group_counts[src][rec["repo_group"]] += 1
                    fh.write(line)
            print(f"[{src}] raw={raw_counts[src]} kept={sum(group_counts[src].values())} "
                  f"({time.perf_counter() - t0:.0f}s)", file=sys.stderr, flush=True)
    finally:
        if pool:
            pool.close()
            pool.join()

    assign = assign_splits(group_counts, order, cfg["split"]["ratios"], cfg["split"]["seed"])
    split_counts: dict[str, Counter] = defaultdict(Counter)
    quality: dict[str, QualityStats] = defaultdict(QualityStats)
    quality_split: dict[str, QualityStats] = defaultdict(QualityStats)
    lang_kept: Counter = Counter()
    handles = {s: (out_dir / f"{s}.jsonl").open("w", encoding="utf-8") for s in SPLITS}
    try:
        for src in order:
            path = work / f"{src}.jsonl"
            if not path.exists():
                continue
            with path.open(encoding="utf-8") as fh:
                for line in fh:
                    rec = json.loads(line)
                    rec["split"] = assign[rec["repo_group"]]
                    handles[rec["split"]].write(json.dumps(rec, ensure_ascii=False) + "\n")
                    split_counts[src][rec["split"]] += 1
                    quality[src].add(rec)
                    quality_split[rec["split"]].add(rec)
                    lang_kept[rec["language"]] += 1
    finally:
        for h in handles.values():
            h.close()

    # Leakage audit: no repository group may appear in two splits.
    groups_per_split = {s: {g for g, sp in assign.items() if sp == s} for s in SPLITS}
    overlap = {f"{a}&{b}": len(groups_per_split[a] & groups_per_split[b])
               for i, a in enumerate(SPLITS) for b in SPLITS[i + 1:]}
    per_source = {}
    for src in order:
        kept = sum(split_counts[src].values())
        removed = dict(sorted(reasons[src].items(), key=lambda kv: -kv[1]))
        dups = sum(v for k, v in reasons[src].items() if k.startswith("duplicate"))
        per_source[src] = {
            "available": src not in unavailable, "unavailable_reason": unavailable.get(src),
            "original_examples": raw_counts[src], "valid_examples": kept,
            "removed_examples": raw_counts[src] - kept, "duplicates": dups,
            "removed_by_reason": removed,
            "original_examples_per_language": dict(lang_raw[src]),
            "splits": {s: split_counts[src][s] for s in SPLITS},
            "repositories": len(group_counts[src]),
            "repositories_per_split": {s: len({g for g in group_counts[src] if assign.get(g) == s}) for s in SPLITS},
            "quality": quality[src].summary() if src in quality else None,
            "provenance": provenance(cfg, src),
        }
    report = {
        "created_at": now(), "runtime_sec": round(time.perf_counter() - started, 1), "limit_per_source": limit,
        "config": {"preprocessing": cfg["preprocessing"], "split": cfg["split"]},
        "totals": {
            "original_examples": sum(raw_counts.values()),
            "valid_examples": sum(sum(c.values()) for c in split_counts.values()),
            "removed_examples": sum(raw_counts.values()) - sum(sum(c.values()) for c in split_counts.values()),
            "duplicates": sum(p["duplicates"] for p in per_source.values()),
            "examples_per_split": {s: sum(c[s] for c in split_counts.values()) for s in SPLITS},
            "valid_examples_per_language": dict(lang_kept),
            "original_examples_per_language": dict(sum((Counter(v) for v in lang_raw.values()), Counter())),
            "repository_groups": len(assign),
            "repository_overlap_between_splits": overlap,
        },
        "quality_per_split": {s: quality_split[s].summary() for s in SPLITS if s in quality_split},
        "sources": per_source,
    }
    write_json(out_dir / "dataset_report.json", report)
    md = resolve(cfg["output"]["report_md"])
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text(render_markdown(report), encoding="utf-8")
    for p in work.glob("*.jsonl"):
        p.unlink()
    work.rmdir()
    return report


# --------------------------------------------------------------------------- markdown report

def render_markdown(r: dict[str, Any]) -> str:
    t = r["totals"]
    L = ["# DocGen dataset report", "",
         f"Generated by `python -m training.docgen.prepare` on {r['created_at']} "
         f"(runtime {r['runtime_sec']} s{', limit ' + str(r['limit_per_source']) + ' rows/source' if r['limit_per_source'] else ''}).",
         "All figures are computed from the downloaded files; nothing is estimated.", "",
         "## Totals", "",
         "| Metric | Value |", "|---|---|",
         f"| Original examples | {t['original_examples']:,} |",
         f"| Valid examples | {t['valid_examples']:,} |",
         f"| Removed examples | {t['removed_examples']:,} |",
         f"| of which duplicates | {t['duplicates']:,} |",
         f"| Repository groups | {t['repository_groups']:,} |",
         f"| Repository overlap between splits | {', '.join(f'{k}: {v}' for k, v in t['repository_overlap_between_splits'].items())} |",
         "", "## Examples per dataset and split", "",
         "| Dataset | Original | Valid | Removed | Duplicates | Train | Validation | Test | Repos (train/val/test) |",
         "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for name, s in r["sources"].items():
        if not s["available"]:
            L.append(f"| {name} | - | - | - | - | - | - | - | unavailable: {s['unavailable_reason']} |")
            continue
        sp, rp = s["splits"], s["repositories_per_split"]
        L.append(f"| {name} | {s['original_examples']:,} | {s['valid_examples']:,} | {s['removed_examples']:,} | "
                 f"{s['duplicates']:,} | {sp['train']:,} | {sp['validation']:,} | {sp['test']:,} | "
                 f"{rp['train']}/{rp['validation']}/{rp['test']} |")
    es = t["examples_per_split"]
    tot = max(sum(es.values()), 1)
    L += [f"| **total** | {t['original_examples']:,} | {t['valid_examples']:,} | {t['removed_examples']:,} | "
          f"{t['duplicates']:,} | {es['train']:,} ({100 * es['train'] / tot:.1f}%) | "
          f"{es['validation']:,} ({100 * es['validation'] / tot:.1f}%) | {es['test']:,} ({100 * es['test'] / tot:.1f}%) | |",
          "", "## Examples per programming language", "",
          "| Language | Original | Valid |", "|---|---:|---:|"]
    for lang, n in sorted(t["original_examples_per_language"].items(), key=lambda kv: -kv[1]):
        L.append(f"| {lang} | {n:,} | {t['valid_examples_per_language'].get(lang, 0):,} |")
    L += ["", "Only Python is kept: the input representation relies on the Python AST, so other languages "
          "(Code2Doc) are excluded as `excluded_incompatible_language` instead of being mixed in blindly.", "",
          "## Removed examples by reason", ""]
    for name, s in r["sources"].items():
        if s["available"] and s["removed_by_reason"]:
            L.append(f"**{name}**: " + ", ".join(f"`{k}` {v:,}" for k, v in s["removed_by_reason"].items()))
            L.append("")
    L += ["## Documentation quality (valid examples)", "",
          "| Dataset | Target words (median / p95 / max) | Args section | Returns section | Raises section | "
          "Param coverage | Returning funcs with Returns doc | Styles |", "|---|---|---:|---:|---:|---:|---:|---|"]
    for name, s in [*r["sources"].items(), *[(f"split:{k}", {"available": True, "quality": v}) for k, v in r["quality_per_split"].items()]]:
        q = s.get("quality") if s["available"] else None
        if not q or not q["examples"]:
            continue
        tw = q["target_words"]
        L.append(f"| {name} | {tw['median']} / {tw['p95']} / {tw['max']} | {q['pct_with_params_section']}% | "
                 f"{q['pct_with_returns_section']}% | {q['pct_with_raises_section']}% | {q['mean_param_coverage_pct']}% | "
                 f"{q['pct_returning_functions_with_returns_doc']}% | "
                 + ", ".join(f"{k} {v:,}" for k, v in q["docstring_styles"].items()) + " |")
    L += ["", "Param coverage = documented signature parameters / signature parameters (functions with parameters).",
          "", "## Licensing and provenance", "", "| Dataset | Hub id | Revision | License |", "|---|---|---|---|"]
    for name, s in r["sources"].items():
        p = s["provenance"]
        L.append(f"| {name} | {p.get('hf_id') or '-'} | {p.get('revision') or '-'} | {p.get('license') or '-'} |")
    L.append("")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sources", nargs="*", help="subset of sources (default: all enabled)")
    ap.add_argument("--limit", type=int, help="process only the first N raw rows of each source")
    ap.add_argument("--workers", type=int)
    args = ap.parse_args()
    report = prepare(load_config(), args.sources, args.limit, args.workers)
    print(json.dumps(report["totals"], indent=2))


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
