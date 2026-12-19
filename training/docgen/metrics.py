"""Text and structure metrics for generated documentation (shared by training-time validation and evaluation)."""

from __future__ import annotations

import re
from typing import Any

SECTION_RE = re.compile(r"^(Args|Returns|Raises):\s*$", re.MULTILINE)
ITEM_RE = re.compile(r"^\s{2,}\*{0,2}([A-Za-z_][\w.]*)\s*(?:\([^)]*\))?\s*:", re.MULTILINE)


def tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z_]\w*|\d+|[^\sA-Za-z_\d]", text.lower())


def sections(text: str) -> dict[str, Any]:
    """Split a rendered target into summary / Args / Returns / Raises (the format produced by render_target)."""
    parts = SECTION_RE.split(text)
    out: dict[str, Any] = {"summary": parts[0].strip(), "Args": None, "Returns": None, "Raises": None}
    for name, body in zip(parts[1::2], parts[2::2]):
        out[name] = body
    out["arg_names"] = ITEM_RE.findall(out["Args"]) if out["Args"] else []
    out["raise_names"] = ITEM_RE.findall(out["Raises"]) if out["Raises"] else []
    return out


def bleu4(refs: list[str], hyps: list[str]) -> float:
    from nltk.translate.bleu_score import SmoothingFunction, corpus_bleu

    if not refs:
        return 0.0
    return round(100 * corpus_bleu([[tokens(r)] for r in refs], [tokens(h) for h in hyps],
                                   smoothing_function=SmoothingFunction().method4), 2)


def rouge_l(refs: list[str], hyps: list[str]) -> float:
    from rouge_score import rouge_scorer

    if not refs:
        return 0.0
    sc = rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True)
    return round(100 * sum(sc.score(r, h)["rougeL"].fmeasure for r, h in zip(refs, hyps)) / len(refs), 2)


def _f1(tp: int, fp: int, fn: int) -> float | None:
    if tp + fp + fn == 0:
        return None
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return round(100 * (2 * p * r / (p + r) if p + r else 0.0), 2)


def structure(refs: list[str], hyps: list[str], signatures: list[list[str]]) -> dict[str, Any]:
    """Section presence F1 (Args / Returns / Raises), parameter-name recall against the reference and
    parameter-name precision against the real signature (documented names that do not exist = hallucinations)."""
    counts = {s: [0, 0, 0] for s in ("Args", "Returns", "Raises")}
    rec_hit = rec_tot = prec_hit = prec_tot = 0
    for ref, hyp, sig in zip(refs, hyps, signatures):
        r, h = sections(ref), sections(hyp)
        for s, c in counts.items():
            rp, hp = r[s] is not None, h[s] is not None
            c[0] += rp and hp
            c[1] += hp and not rp
            c[2] += rp and not hp
        ref_names = set(r["arg_names"])
        rec_tot += len(ref_names)
        rec_hit += len(ref_names & set(h["arg_names"]))
        prec_tot += len(h["arg_names"])
        prec_hit += sum(n in set(sig) for n in h["arg_names"])
    return {
        "section_f1": {s: _f1(*c) for s, c in counts.items()},
        "param_name_recall": round(100 * rec_hit / rec_tot, 2) if rec_tot else None,
        "param_name_precision_vs_signature": round(100 * prec_hit / prec_tot, 2) if prec_tot else None,
    }


def all_metrics(refs: list[str], hyps: list[str], signatures: list[list[str]]) -> dict[str, Any]:
    return {"examples": len(refs), "bleu4": bleu4(refs, hyps), "rougeL": rouge_l(refs, hyps),
            "summary_rougeL": rouge_l([sections(r)["summary"] for r in refs], [sections(h)["summary"] for h in hyps]),
            **structure(refs, hyps, signatures)}
