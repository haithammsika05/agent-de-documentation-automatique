"""Step 2 — Clean: normalise text, enforce size limits, scan for secrets / personal data, check licences.

raw/codedoc_raw.jsonl (+ raw/imported/*.jsonl) → processed/cleaned.jsonl, processed/cleaning_rejected.jsonl
"""

from __future__ import annotations

import argparse
import re
from collections import Counter

from dataset.scripts.common import ALLOWED_LICENSES, DATASET, PROCESSED, RAW, read_jsonl, write_json, write_jsonl

MAX_INPUT = 12000
MAX_OUTPUT = 16000
MIN_OUTPUT = 40
SECRET_PATTERNS = {
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36}"),
    "slack_token": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "hardcoded_password": re.compile(r"(?i)\b(password|passwd|secret|api_key)\s*=\s*['\"][^'\"\s]{8,}['\"]"),
}
EMAIL = re.compile(r"\b[\w.+-]+@([\w-]+\.)+[a-zA-Z]{2,}\b")
SAFE_EMAIL_DOMAINS = ("example.com", "example.org", "test.com", "localhost")


def normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return text.strip("\n") + "\n"


def mask_emails(text: str) -> tuple[str, int]:
    count = 0

    def rep(m: re.Match) -> str:
        nonlocal count
        if m.group(0).lower().endswith(SAFE_EMAIL_DOMAINS):
            return m.group(0)
        count += 1
        return "user@example.com"

    return EMAIL.sub(rep, text), count


def clean(rows: list[dict]) -> tuple[list[dict], list[dict], dict]:
    kept, rejected = [], []
    stats: Counter = Counter()
    for r in rows:
        reasons = []
        for key in ("instruction", "input", "output"):
            if not isinstance(r.get(key), str):
                reasons.append(f"missing_{key}")
        if reasons:
            rejected.append({**r, "rejection_reasons": reasons})
            continue
        r = dict(r)
        r["instruction"] = " ".join(r["instruction"].split())
        r["input"] = normalise(r["input"])
        r["output"] = normalise(r["output"])
        if len(r["input"]) > MAX_INPUT:
            reasons.append("input_too_long")
        if len(r["output"]) > MAX_OUTPUT:
            reasons.append("output_too_long")
        if len(r["output"].strip()) < MIN_OUTPUT:
            reasons.append("output_too_short")
        for name, pat in SECRET_PATTERNS.items():
            if pat.search(r["input"]) or pat.search(r["output"]):
                reasons.append(f"secret:{name}")
        if r.get("source") == "github":
            prov = r.get("provenance") or {}
            if not prov.get("repo") or not prov.get("commit"):
                reasons.append("missing_provenance")
        if r.get("license") not in ALLOWED_LICENSES:
            reasons.append("license_not_allowed")
        r["input"], n1 = mask_emails(r["input"])
        r["output"], n2 = mask_emails(r["output"])
        if n1 + n2:
            stats["emails_masked"] += n1 + n2
        if reasons:
            stats.update(reasons)
            rejected.append({**r, "rejection_reasons": reasons})
        else:
            kept.append(r)
    return kept, rejected, dict(stats)


def main() -> None:
    ap = argparse.ArgumentParser(description="Clean the raw DocuAgent-CodeDoc dataset")
    ap.parse_args()
    rows = read_jsonl(RAW)
    for extra in sorted((DATASET / "raw" / "imported").glob("*.jsonl")):
        rows += [{**r, "source": r.get("source", "imported")} for r in read_jsonl(extra)]
    kept, rejected, stats = clean(rows)
    write_jsonl(PROCESSED / "cleaned.jsonl", kept)
    write_jsonl(PROCESSED / "cleaning_rejected.jsonl", rejected)
    summary = {"input": len(rows), "kept": len(kept), "rejected": len(rejected), "details": stats}
    write_json(PROCESSED / "cleaning_summary.json", summary)
    print(summary)


if __name__ == "__main__":
    main()
