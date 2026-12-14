"""Clean, filter, deduplicate and split CodeSearchNet-Python into train / validation / test.

    python -m training.scripts.preprocess            # uses training/config.yaml
    python -m training.scripts.preprocess --force    # rebuild even if the processed files are up to date

Input : the parquet files downloaded by ``download_dataset.py`` (columns repo, path, func_name, code, docstring,
        summary, partition, url).
Output: data/processed/{train,validation,test}.parquet, data/processed/manifest.json and
        reports/dataset_statistics.json.

* The split comes from the ``partition`` column (train / valid / test): rows are never moved between splits.
* ``code`` embeds the docstring, which is the answer the model must learn to write: it is removed from the input.
* The target is the ``summary`` column (cleaned), or the first sentence of ``docstring`` when ``summary`` is empty.
* Duplicates are detected on the normalised code. Test rows win over validation rows, which win over train rows,
  so a function present in the test split can never also appear in training data.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from training.scripts.common import REPORTS, SPLITS, load_config, now, read_json, resolve, write_json
from training.scripts.download_dataset import REQUIRED_COLUMNS, cached_manifest, parquet_files, raw_dir

PARTITIONS = {"train": "train", "valid": "validation", "validation": "validation", "test": "test"}
SPLIT_PRIORITY = ("test", "validation", "train")  # dedup order: a test function is never kept in train
_TRIPLE = re.compile(r'^[ \t]*[rRuUbBfF]{0,2}("""|\'\'\')')
_SECTION = re.compile(r"^\s*(:param|:type|:return|:rtype|:raises?|@param|@return|args?:|arguments:|parameters?:|returns?:|"
                      r"yields?:|raises?:|examples?:|notes?:|>>>|-{3,}|={3,})", re.I)


# --------------------------------------------------------------------------- code cleaning

def normalize_indent(code: str) -> str:
    """CodeSearchNet keeps the original body indentation of methods (``def`` at column 0, body at 8 spaces)."""
    lines = code.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").split("\n")
    if len(lines) < 2 or lines[0][:1].isspace():
        return "\n".join(lines)
    body = [ln for ln in lines[1:] if ln.strip()]
    if not body:
        return "\n".join(lines)
    m = min(len(ln) - len(ln.lstrip(" ")) for ln in body)
    if m <= 4:
        return "\n".join(lines)
    cut = m - 4
    return "\n".join([lines[0]] + [ln[cut:] if ln[:cut].strip() == "" else ln for ln in lines[1:]])


def _header_end(lines: list[str]) -> int | None:
    """Index of the line that closes the ``def``/``class`` header (balanced brackets, ends with ':')."""
    depth = 0
    for i, ln in enumerate(lines):
        code = ln.split("#", 1)[0]
        depth += sum(code.count(c) for c in "([{") - sum(code.count(c) for c in ")]}")
        if depth <= 0 and code.rstrip().endswith(":") and re.search(r"\b(def|class)\b", "\n".join(lines[: i + 1])):
            return i
    return None


def _strip_docstring_regex(lines: list[str]) -> tuple[list[str], bool]:
    end = _header_end(lines)
    if end is None:
        return lines, False
    i = end + 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return lines, False
    m = _TRIPLE.match(lines[i])
    if m:
        quote = m.group(1)
        rest = lines[i][m.end():]
        if quote in rest:
            return lines[:i] + lines[i + 1:], True
        for j in range(i + 1, len(lines)):
            if quote in lines[j]:
                return lines[:i] + lines[j + 1:], True
        return lines, False
    if re.match(r'^\s*[rRuU]{0,2}(["\']).*\1\s*$', lines[i]):  # one-line "..." docstring
        return lines[:i] + lines[i + 1:], True
    return lines, False


def strip_docstring(code: str) -> tuple[str, bool, bool]:
    """Remove the docstring of the function. Returns (code, removed, parsed_with_ast)."""
    lines = code.split("\n")
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):  # Python 2 code, truncated code ...
        new, removed = _strip_docstring_regex(lines)
        return "\n".join(new), removed, False
    node = next((n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))), None)
    if node is None or not node.body:
        return code, False, True
    first = node.body[0]
    if not (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)):
        return code, False, True
    start, end = first.lineno, first.end_lineno or first.lineno
    if start == node.lineno:  # def f(): "doc"  (docstring on the header line)
        return code, False, True
    new = lines[: start - 1] + lines[end:]
    return "\n".join(new), True, True


def clean_code(code: str, strip_doc: bool = True) -> tuple[str, dict]:
    code = normalize_indent(code)
    info = {"docstring_removed": False, "ast_ok": False}
    if strip_doc:
        code, info["docstring_removed"], info["ast_ok"] = strip_docstring(code)
    lines = [ln.rstrip() for ln in code.split("\n")]
    out: list[str] = []
    for ln in lines:  # collapse runs of blank lines left by the removal
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip("\n"), info


def code_key(code: str) -> str:
    """Hash of the code with comments and whitespace removed (exact-duplicate detection)."""
    no_comments = re.sub(r"(?m)#.*$", "", code)
    return hashlib.sha1(re.sub(r"\s+", "", no_comments).encode("utf-8")).hexdigest()


def body_is_empty(code: str) -> bool:
    lines = code.split("\n")
    end = _header_end(lines)
    if end is None:
        return True
    rest = [ln for ln in lines[end + 1:] if ln.strip() and not ln.strip().startswith("#")]
    return not rest


# --------------------------------------------------------------------------- documentation cleaning

def clean_text(text: str | None) -> str:
    if not isinstance(text, str):
        return ""
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"\s+([;,.:!?)\]}])", r"\1", t)   # "values ; return" -> "values; return"
    t = re.sub(r"([(\[{])\s+", r"\1", t)
    t = re.sub(r"(?<=[A-Za-z]) - (?=[A-Za-z])", "-", t)  # tokenised hyphens: "k - nearest" -> "k-nearest"
    t = re.sub(r"\s*`\s*`\s*", "``", t)
    t = t.strip(" \"'`")
    return t


def first_sentence(docstring: str | None) -> str:
    """First sentence of the first paragraph, ignoring parameter sections and doctests."""
    if not isinstance(docstring, str):
        return ""
    para: list[str] = []
    for ln in docstring.strip().split("\n"):
        if not ln.strip():
            if para:
                break
            continue
        if _SECTION.match(ln):
            break
        para.append(ln.strip())
    text = clean_text(" ".join(para))
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def finalize_target(text: str) -> str:
    text = text.rstrip(":;, ")
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?" else text + "."


def is_mostly_english(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) >= 0.95


def build_target(summary: str | None, docstring: str | None) -> tuple[str, str]:
    s = clean_text(summary)
    if s:
        return finalize_target(s), "summary"
    d = first_sentence(docstring)
    return (finalize_target(d), "docstring") if d else ("", "none")


# --------------------------------------------------------------------------- one row

def _as_str(val: Any) -> str | None:
    if isinstance(val, str):
        return val
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return None


def process_row(row: dict[str, Any], pcfg: dict[str, Any]) -> tuple[dict | None, str]:
    """Validate and clean one raw row. Returns (record, "ok") or (None, rejection_reason)."""
    norm: dict[str, Any] = {}
    for col in REQUIRED_COLUMNS:
        val = _as_str(row.get(col))
        if col in ("summary", "docstring"):
            norm[col] = val
            continue
        if val is None:
            return None, f"missing_{col}"
        norm[col] = val
    row = norm
    split = PARTITIONS.get(row["partition"].strip().lower())
    if split is None:
        return None, "unknown_partition"
    raw_code = row["code"]
    if not raw_code.strip():
        return None, "empty_code"
    if "\x00" in raw_code or "�" in raw_code:
        return None, "corrupted_code"
    code, info = clean_code(raw_code, pcfg.get("strip_docstring_from_code", True))
    if pcfg.get("strip_docstring_from_code", True) and not info["docstring_removed"] \
            and isinstance(row.get("docstring"), str) and row["docstring"].strip():
        return None, "docstring_not_removable"  # the input would contain the answer
    if not re.search(r"^\s*(async\s+)?def\s", code, re.M):
        return None, "not_a_function"
    if body_is_empty(code):
        return None, "empty_body"
    if len(code) > pcfg["max_code_chars"] or code.count("\n") + 1 > pcfg["max_code_lines"]:
        return None, "too_large"
    target, source = build_target(row.get("summary"), row.get("docstring"))
    if not target:
        return None, "missing_summary_and_docstring"
    words = len(target.split())
    if words < pcfg["min_target_words"]:
        return None, "target_too_short"
    if words > pcfg["max_target_words"]:
        return None, "target_too_long"
    if not is_mostly_english(target):
        return None, "target_not_english"
    uid = hashlib.sha1(f"{row['url']}|{row['func_name']}".encode("utf-8")).hexdigest()[:16]
    return {"id": uid, "split": split, "repo": row["repo"], "path": row["path"], "func_name": row["func_name"],
            "url": row["url"], "code": code, "summary": target, "docstring": clean_text(row.get("docstring")),
            "target": target, "target_source": source, "docstring_removed": info["docstring_removed"],
            "ast_ok": info["ast_ok"], "code_key": code_key(code)}, "ok"


def deduplicate(records_by_split: dict[str, list[dict]]) -> tuple[dict[str, list[dict]], dict[str, int]]:
    """Exact dedup on normalised code; splits are processed test -> validation -> train."""
    seen: dict[str, str] = {}
    kept: dict[str, list[dict]] = {s: [] for s in SPLITS}
    counts = {"within_split": 0, "cross_split": 0}
    for split in SPLIT_PRIORITY:
        for r in records_by_split.get(split, []):
            prev = seen.get(r["code_key"])
            if prev is None:
                seen[r["code_key"]] = split
                kept[split].append(r)
            elif prev == split:
                counts["within_split"] += 1
            else:
                counts["cross_split"] += 1
    return kept, counts


# --------------------------------------------------------------------------- pipeline

def iter_raw_rows(files: list[Path], batch_size: int = 20000) -> Iterable[dict]:
    import pyarrow.parquet as pq

    for p in files:
        pf = pq.ParquetFile(p)
        missing = [c for c in REQUIRED_COLUMNS if c not in set(pf.schema_arrow.names)]
        if missing:
            raise RuntimeError(f"Raw parquet file {p} is missing required columns: {missing}")
        if pf.metadata.num_rows <= 0:
            raise RuntimeError(f"Raw parquet file {p} contains 0 rows (headers only).")
        for batch in pf.iter_batches(batch_size=batch_size, columns=list(REQUIRED_COLUMNS)):
            yield from batch.to_pylist()


def _processed_files_valid(out_dir: Path) -> bool:
    import pyarrow.parquet as pq

    for s in SPLITS:
        p = out_dir / f"{s}.parquet"
        if not p.exists() or p.stat().st_size == 0:
            return False
        try:
            pf = pq.ParquetFile(p)
        except Exception:
            return False
        cols = set(pf.schema_arrow.names)
        if pf.metadata.num_rows <= 0 or "code" not in cols or "summary" not in cols:
            return False
    return True


def _summary(values: list[int]) -> dict[str, float]:
    if not values:
        return {"min": 0, "median": 0, "mean": 0, "max": 0}
    v = sorted(values)
    return {"min": v[0], "median": v[len(v) // 2], "mean": round(sum(v) / len(v), 1), "max": v[-1]}


def run(cfg: dict, force: bool = False, rows: Iterable[dict] | None = None, out_dir: Path | None = None,
        stats_file: Path | None = None) -> dict[str, Any]:
    import pyarrow as pa
    import pyarrow.parquet as pq
    from tqdm import tqdm

    pcfg = cfg["dataset"]["preprocessing"]
    out_dir = out_dir or resolve(cfg["dataset"]["processed_dir"])
    stats_file = stats_file or (REPORTS / "dataset_statistics.json")
    raw_info: dict[str, Any] = {}
    total_rows = None
    from_raw = rows is None
    if rows is None:
        man = cached_manifest(cfg)
        if not man:
            raise SystemExit("The raw dataset is not downloaded (or incomplete). Run: python -m training.scripts.download_dataset")
        existing = read_json(out_dir / "manifest.json")
        if not force and existing and existing.get("raw_downloaded_at") == man["downloaded_at"] \
                and existing.get("preprocessing") == pcfg and _processed_files_valid(out_dir):
            print("Processed dataset is up to date - nothing to do (use --force to rebuild).", file=sys.stderr)
            return read_json(stats_file) or existing
        files = parquet_files(raw_dir(cfg))
        rows = iter_raw_rows(files)
        total_rows = man["rows"]
        raw_info = {"raw_rows": man["rows"], "raw_size_bytes": man["size_bytes"], "raw_files": len(man["files"]),
                    "raw_downloaded_at": man["downloaded_at"]}

    by_split: dict[str, list[dict]] = {s: [] for s in SPLITS}
    reasons: Counter = Counter()
    raw_partitions: Counter = Counter()
    n = 0
    for row in tqdm(rows, total=total_rows, desc="preprocess", unit="row", mininterval=2, file=sys.stderr):
        n += 1
        raw_partitions[str(row.get("partition"))] += 1
        rec, reason = process_row(row, pcfg)
        if rec is None:
            reasons[reason] += 1
            continue
        by_split[rec["split"]].append(rec)
    valid_count = sum(len(v) for v in by_split.values())
    kept, dup = deduplicate(by_split)
    all_kept = [r for s in SPLITS for r in kept[s]]
    if n == 0:
        raise RuntimeError("Preprocessing aborted: input dataset contains 0 rows (headers only).")
    if not all_kept:
        raise RuntimeError(
            f"Preprocessing aborted: all {n} rows were rejected ({dict(reasons.most_common())}). "
            "Refusing to write empty header-only Parquet files."
        )
    if from_raw:
        empty_splits = [s for s in SPLITS if not kept[s]]
        if empty_splits:
            raise RuntimeError(
                f"Preprocessing aborted: split(s) {empty_splits} ended up empty after filtering "
                f"(reasons={dict(reasons.most_common())})."
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    cols = ["id", "repo", "path", "func_name", "url", "code", "summary", "docstring", "target", "target_source"]
    split_stats = {}
    for s in SPLITS:
        recs = kept[s]
        table = pa.Table.from_pylist([{c: r[c] for c in cols} for r in recs],
                                     schema=pa.schema([(c, pa.string()) for c in cols]))
        dest = out_dir / f"{s}.parquet"
        tmp = out_dir / f"{s}.parquet.tmp"
        pq.write_table(table, tmp, compression="zstd")
        tmp.replace(dest)
        split_stats[s] = {"examples": len(recs), "repositories": len({r["repo"] for r in recs}),
                          "target_from_summary": sum(r["target_source"] == "summary" for r in recs),
                          "target_from_docstring": sum(r["target_source"] == "docstring" for r in recs),
                          "code_chars": _summary([len(r["code"]) for r in recs]),
                          "target_words": _summary([len(r["target"].split()) for r in recs]),
                          "file_size_bytes": dest.stat().st_size}
    stats = {
        "dataset": cfg["dataset"]["hf_id"], "created_at": now(), **raw_info,
        "input_rows": n,
        "raw_partitions": dict(raw_partitions),
        "invalid_samples": sum(reasons.values()),
        "invalid_by_reason": dict(reasons.most_common()),
        "valid_before_dedup": valid_count,
        "duplicates_removed": dup["within_split"] + dup["cross_split"],
        "duplicates_within_split": dup["within_split"],
        "duplicates_cross_split_removed_from_lower_priority_split": dup["cross_split"],
        "total_examples": len(all_kept),
        "train_examples": len(kept["train"]), "validation_examples": len(kept["validation"]), "test_examples": len(kept["test"]),
        "splits": split_stats,
        "columns": cols,
        "docstrings_removed_from_code": sum(r["docstring_removed"] for r in all_kept),
        "python3_parseable": sum(r["ast_ok"] for r in all_kept),
        "processed_size_bytes": sum(v["file_size_bytes"] for v in split_stats.values()),
        "preprocessing": pcfg,
    }
    write_json(stats_file, stats)
    write_json(out_dir / "manifest.json", {"dataset": cfg["dataset"]["hf_id"], "created_at": stats["created_at"],
                                           "raw_downloaded_at": raw_info.get("raw_downloaded_at"), "preprocessing": pcfg,
                                           "columns": cols, "counts": {s: len(kept[s]) for s in SPLITS}})
    return stats


def load_split(cfg: dict, split: str, limit: int | None = None, seed: int = 42,
               columns: list[str] | None = None) -> list[dict]:
    """Read a processed split efficiently; ``limit`` draws a reproducible random subset without loading all rows."""
    import random
    import pyarrow.parquet as pq

    path = resolve(cfg["dataset"]["processed_dir"]) / f"{split}.parquet"
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python -m training.scripts.preprocess")
    pf = pq.ParquetFile(path)
    total = pf.metadata.num_rows
    if total <= 0:
        raise SystemExit(f"{path} contains 0 rows (headers only). Run: python -m training.scripts.preprocess --force")
    avail = set(pf.schema_arrow.names)
    if "code" not in avail or ("summary" not in avail and "target" not in avail):
        raise SystemExit(f"{path} is missing required columns ('code' and 'summary'/'target'). Found: {sorted(avail)}")
    selected = [c for c in (columns or list(pf.schema_arrow.names)) if c in avail]
    for req in ("id", "code", "summary", "target"):
        if req in avail and req not in selected:
            selected.append(req)

    if limit is not None and limit < total:
        wanted = sorted(random.Random(seed).sample(range(total), limit))
        rows: list[dict] = []
        pos, wi = 0, 0
        for batch in pf.iter_batches(batch_size=8192, columns=selected):
            n_batch = batch.num_rows
            end = pos + n_batch
            indices = []
            while wi < len(wanted) and wanted[wi] < end:
                indices.append(wanted[wi] - pos)
                wi += 1
            if indices:
                rows.extend(batch.take(indices).to_pylist())
            pos = end
            if wi >= len(wanted):
                break
    else:
        rows = pq.read_table(path, columns=selected).to_pylist()

    for r in rows:
        desc = r.get("summary") or r.get("target") or ""
        r["summary"] = desc
        r["target"] = r.get("target") or desc
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    stats = run(load_config(), force=args.force)
    print(json.dumps({k: v for k, v in stats.items() if k not in ("splits", "preprocessing")}, indent=2))


if __name__ == "__main__":
    main()
