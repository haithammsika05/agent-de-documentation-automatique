"""Step 3 — Remove exact and near duplicates.

Exact: identical (task, normalised instruction-free input).  Near: same task and language and a Jaccard
similarity ≥ threshold between token 5-gram shingles of the input with comments/docstrings and identifiers
normalised (catches the same code renamed or re-commented).

processed/cleaned.jsonl → processed/deduplicated.jsonl, processed/duplicates.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import re
from collections import defaultdict

from dataset.scripts.common import PROCESSED, read_jsonl, write_json, write_jsonl

KEYWORDS = {
    "def", "return", "if", "else", "elif", "for", "while", "in", "not", "and", "or", "class", "import", "from", "raise",
    "try", "except", "function", "const", "let", "var", "new", "throw", "this", "self", "public", "private", "static",
    "void", "int", "double", "boolean", "String", "true", "false", "None", "null", "True", "False", "export", "async", "await",
}


def strip_comments(code: str) -> str:
    code = re.sub(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'', " ", code)
    code = re.sub(r"/\*[\s\S]*?\*/", " ", code)
    code = re.sub(r"(?m)#.*$|//.*$", " ", code)
    return code


def tokens(code: str, keep_comments: bool = False) -> list[str]:
    toks = re.findall(r"[A-Za-z_]\w*|\d+|\S", code if keep_comments else strip_comments(code))
    return [t if t in KEYWORDS or not re.match(r"[A-Za-z_]", t) else "ID" for t in toks]


def shingles(toks: list[str], k: int = 5) -> set[int]:
    return {hash(tuple(toks[i : i + k])) for i in range(max(1, len(toks) - k + 1))}


def jaccard(a: set[int], b: set[int]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def deduplicate(rows: list[dict], threshold: float = 0.9) -> tuple[list[dict], list[dict]]:
    kept, dups = [], []
    exact: dict[str, str] = {}
    buckets: dict[tuple, list[tuple[str, set[int]]]] = defaultdict(list)
    for r in rows:
        key = hashlib.sha256(f"{r['task_type']}\n{r['input'].strip()}".encode()).hexdigest()
        if key in exact:
            dups.append({**r, "duplicate_of": exact[key], "duplicate_kind": "exact"})
            continue
        # drift examples differ precisely by their comments, so comments are kept for them
        sh = shingles(tokens(r["input"], keep_comments=r["task_type"] == "drift_detection"))
        bucket = buckets[(r["task_type"], r["language"])]
        near = next((rid for rid, s in bucket if jaccard(sh, s) >= threshold), None)
        if near is not None:
            dups.append({**r, "duplicate_of": near, "duplicate_kind": "near"})
            continue
        exact[key] = r["id"]
        bucket.append((r["id"], sh))
        kept.append(r)
    return kept, dups


def main() -> None:
    ap = argparse.ArgumentParser(description="Deduplicate the cleaned dataset")
    ap.add_argument("--threshold", type=float, default=0.9)
    args = ap.parse_args()
    rows = read_jsonl(PROCESSED / "cleaned.jsonl")
    kept, dups = deduplicate(rows, args.threshold)
    write_jsonl(PROCESSED / "deduplicated.jsonl", kept)
    write_jsonl(PROCESSED / "duplicates.jsonl", dups)
    summary = {"input": len(rows), "kept": len(kept), "exact_duplicates": sum(d["duplicate_kind"] == "exact" for d in dups),
               "near_duplicates": sum(d["duplicate_kind"] == "near" for d in dups), "threshold": args.threshold}
    write_json(PROCESSED / "dedup_summary.json", summary)
    print(summary)


if __name__ == "__main__":
    main()
