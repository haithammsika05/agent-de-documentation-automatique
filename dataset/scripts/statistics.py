"""Step 7 — Dataset statistics and quality report.

Reads every pipeline stage and writes reports/statistics.json and reports/quality_report.md.  All numbers come
from the files on disk: nothing is estimated or hard-coded.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timezone

from dataset.scripts.common import CATEGORY, DATASET, PROCESSED, RAW, REPORTS, SPLITS, read_jsonl, write_json

TARGET_TOTAL = 1500
TARGETS = {"functions": 350, "classes_modules": 250, "api": 300, "readme": 200, "architecture": 200, "drift": 200}


def _load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def length_stats(values: list[int]) -> dict:
    if not values:
        return {"min": 0, "max": 0, "mean": 0, "median": 0}
    v = sorted(values)
    return {"min": v[0], "max": v[-1], "mean": round(sum(v) / len(v), 1), "median": v[len(v) // 2]}


def compute() -> dict:
    raw = read_jsonl(RAW)
    final = read_jsonl(PROCESSED / "validated.jsonl")
    splits = {s: read_jsonl(SPLITS / f"{s}.jsonl") for s in ("train", "validation", "test")}
    cat = Counter(CATEGORY[r["task_type"]] for r in final)
    return {
        "name": "DocuAgent-CodeDoc Dataset",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target_total": TARGET_TOTAL,
        "pipeline": {
            "raw": len(raw),
            "cleaning": _load(PROCESSED / "cleaning_summary.json"),
            "deduplication": _load(PROCESSED / "dedup_summary.json"),
            "validation": _load(PROCESSED / "validation_summary.json"),
            "generation": _load(DATASET / "raw" / "generation_summary.json"),
        },
        "final_verified": len(final),
        "target_reached": len(final) >= TARGET_TOTAL,
        "by_category": {k: {"count": cat.get(k, 0), "target": t} for k, t in TARGETS.items()},
        "by_task": dict(Counter(r["task_type"] for r in final)),
        "by_language": dict(Counter(r["language"] for r in final)),
        "by_framework": dict(Counter(r.get("framework") or "none" for r in final)),
        "by_difficulty": dict(Counter(r["difficulty"] for r in final)),
        "by_source": dict(Counter(r["source"] for r in final)),
        "by_output_origin": dict(Counter(r.get("output_origin", "unknown") for r in final)),
        "input_chars": length_stats([len(r["input"]) for r in final]),
        "output_chars": length_stats([len(r["output"]) for r in final]),
        "splits": {s: {"count": len(v), "by_task": dict(Counter(r["task_type"] for r in v))} for s, v in splits.items()},
        "split_report": _load(SPLITS / "split_report.json"),
    }


def table(d: dict, head: tuple[str, str] = ("Value", "Count")) -> str:
    rows = [f"| {head[0]} | {head[1]} |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in sorted(d.items(), key=lambda x: -x[1])]
    return "\n".join(rows)


def markdown(s: dict) -> str:
    p = s["pipeline"]
    dedup, val, clean = p["deduplication"], p["validation"], p["cleaning"]
    gen_rej = p["generation"].get("rejected_during_generation", {})
    lines = [
        "# DocuAgent-CodeDoc Dataset — Quality report", "",
        f"_Generated {s['generated_at']} by `dataset/scripts/statistics.py` from the files on disk._", "",
        "## Summary", "",
        f"- **Verified examples: {s['final_verified']}** (target {s['target_total']} — "
        + ("reached" if s["target_reached"] else f"**not reached**, {s['target_total'] - s['final_verified']} missing") + ").",
        f"- Raw candidates generated: {p['raw']}; rejected during cleaning: {clean.get('rejected', 0)}; "
        f"exact duplicates: {dedup.get('exact_duplicates', 0)}; near duplicates: {dedup.get('near_duplicates', 0)}; "
        f"failed validation: {val.get('rejected', 0)}.",
        f"- Sources: {', '.join(f'{k} = {v}' for k, v in s['by_source'].items())}. "
        "`synthetic` examples are generated from hand-authored specifications and templates; they are **not** collected "
        "real-world data. `github` examples come from permissively licensed repositories with provenance (repo, commit, path).",
        "- `verified: true` means the output was checked against an independent static re-analysis of the input "
        "(names, parameters, types, endpoints, status codes, drift types). It does **not** mean a human reviewed the prose.",
        "",
        "## Category coverage", "",
        "| Category | Verified | Target |", "|---|---:|---:|",
        *[f"| {k} | {v['count']} | {v['target']} |" for k, v in s["by_category"].items()], "",
        "## By task", "", table(s["by_task"], ("Task", "Count")), "",
        "## By language", "", table(s["by_language"], ("Language", "Count")), "",
        "## By framework", "", table(s["by_framework"], ("Framework", "Count")), "",
        "## By difficulty", "", table(s["by_difficulty"], ("Difficulty", "Count")), "",
        "## By output origin", "", table(s["by_output_origin"], ("Origin", "Count")), "",
        "## Lengths (characters)", "",
        "| Field | min | median | mean | max |", "|---|---:|---:|---:|---:|",
        *[f"| {f} | {v['min']} | {v['median']} | {v['mean']} | {v['max']} |" for f, v in (("input", s["input_chars"]), ("output", s["output_chars"]))], "",
        "## Splits (80/10/10, grouped, leakage-checked)", "",
        "| Split | Count |", "|---|---:|", *[f"| {k} | {v['count']} |" for k, v in s["splits"].items()], "",
        f"Leakage check: **{'passed' if s['split_report'].get('leakage', {}).get('ok') else 'FAILED / not run'}** — "
        f"{s['split_report'].get('components', '?')} connected groups (same spec / repository / API resource cluster) never cross splits.", "",
        "## Rejections", "",
        "### During generation (spec ↔ analyzer cross-check)", "", table(gen_rej, ("Reason", "Count")) if gen_rej else "_None._", "",
        "### During cleaning", "", table(clean.get("details", {}), ("Reason", "Count")) if clean.get("details") else "_None._", "",
        "### During validation", "", table(val.get("rejection_reasons", {}), ("Reason", "Count")) if val.get("rejection_reasons") else "_None._", "",
        "## Known limitations", "",
        "- Most examples are synthetic: diversity is bounded by the number of authored specifications and templates. "
        "Near-duplicate removal (token 5-gram Jaccard ≥ 0.9 with identifiers normalised) deliberately discards template "
        "variants that differ only by names, which is why the verified count is below the raw count.",
        "- Free-text descriptions in synthetic outputs come from the authored specs; they are consistent with the code by "
        "construction but were not individually reviewed by a human.",
        "- Validation checks structural facts. It cannot prove that a natural-language description is the best possible one.",
    ]
    if not s["target_reached"]:
        lines += ["", "## Reaching the 1 500 target", "",
                  "The pipeline is progressive: add verified material and re-run `python -m dataset.scripts.run_pipeline`.",
                  "1. Import real, licence-compatible examples into `dataset/raw/imported/*.jsonl` (same schema, `source: imported`).",
                  "2. Add new specifications in `dataset/scripts/specs/` (functions, classes, API resources).",
                  "3. Every new row goes through the same cleaning, deduplication and validation — no row is counted until it is verified."]
    return "\n".join(lines) + "\n"


def main() -> None:
    argparse.ArgumentParser(description="Compute dataset statistics and the quality report").parse_args()
    s = compute()
    write_json(REPORTS / "statistics.json", s)
    (REPORTS / "quality_report.md").write_text(markdown(s), encoding="utf-8")
    print(json.dumps({"final_verified": s["final_verified"], "target_reached": s["target_reached"],
                      "by_category": s["by_category"]}, indent=2))


if __name__ == "__main__":
    main()
