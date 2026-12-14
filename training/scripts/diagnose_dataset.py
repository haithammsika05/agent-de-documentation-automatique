"""Dataset diagnostic & validation for CodeSearchNet-Python.

    python -m training.scripts.diagnose_dataset
    python -m training.scripts.diagnose_dataset --json

Inspects the real raw and processed Parquet files on disk (never trusting stale JSON manifests alone),
counts valid vs empty/removed rows, prints column names and 5 real (code, summary) examples, and
exits non-zero if the dataset is missing, header-only, or unusable for training.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from training.scripts.common import REPORTS, SPLITS, load_config, now, read_json, resolve
from training.scripts.download_dataset import parquet_files, raw_dir, validate_files


def _inspect_processed_split(path: Path) -> dict[str, Any]:
    """Read real row count, columns, and valid non-empty (code, summary) counts via streaming batches."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    if not path.exists():
        return {"exists": False, "rows": 0, "valid_rows": 0, "empty_rows": 0, "columns": [],
                "error": f"Missing file: {path}"}
    if path.stat().st_size == 0:
        return {"exists": True, "rows": 0, "valid_rows": 0, "empty_rows": 0, "columns": [],
                "error": f"Empty file (0 bytes): {path}"}
    try:
        pf = pq.ParquetFile(path)
    except Exception as exc:
        return {"exists": True, "rows": 0, "valid_rows": 0, "empty_rows": 0, "columns": [],
                "error": f"Unreadable parquet {path}: {exc}"}

    cols = list(pf.schema_arrow.names)
    total = int(pf.metadata.num_rows)
    desc_col = "summary" if "summary" in cols else ("target" if "target" in cols else None)
    if total <= 0:
        return {"exists": True, "rows": 0, "valid_rows": 0, "empty_rows": 0, "columns": cols,
                "size_bytes": path.stat().st_size,
                "error": f"{path.name} contains 0 rows (headers only: {cols})."}
    if "code" not in cols or desc_col is None:
        return {"exists": True, "rows": total, "valid_rows": 0, "empty_rows": total, "columns": cols,
                "size_bytes": path.stat().st_size,
                "error": f"{path.name} missing required columns ('code' and 'summary'/'target'). Found: {cols}"}

    read_cols = ["code", desc_col]
    valid = 0
    for batch in pf.iter_batches(batch_size=32768, columns=read_cols):
        c_arr = batch.column("code")
        d_arr = batch.column(desc_col)
        c_ok = pc.and_(pc.is_valid(c_arr), pc.greater(pc.utf8_length(pc.utf8_trim_whitespace(c_arr)), 0))
        d_ok = pc.and_(pc.is_valid(d_arr), pc.greater(pc.utf8_length(pc.utf8_trim_whitespace(d_arr)), 0))
        both_ok = pc.and_(c_ok, d_ok)
        valid += int(pc.sum(pc.cast(both_ok, "int64")).as_py() or 0)

    empty = total - valid
    err = None
    if valid <= 0:
        err = f"{path.name} has {total} row(s) but 0 usable non-empty (code, {desc_col}) pairs."
    elif "summary" not in cols:
        err = f"{path.name} does not expose a 'summary' column (found {cols}); run preprocess --force."
    return {"exists": True, "rows": total, "valid_rows": valid, "empty_rows": empty, "columns": cols,
            "desc_column": desc_col, "size_bytes": path.stat().st_size, "error": err}


def _sample_examples(path: Path, count: int = 5) -> list[dict[str, str]]:
    """Read up to ``count`` real non-empty (code, summary) examples from a processed Parquet split."""
    import pyarrow.parquet as pq

    if not path.exists() or path.stat().st_size == 0:
        return []
    try:
        pf = pq.ParquetFile(path)
    except Exception:
        return []
    if pf.metadata.num_rows <= 0:
        return []
    avail = set(pf.schema_arrow.names)
    desc_col = "summary" if "summary" in avail else ("target" if "target" in avail else None)
    if "code" not in avail or desc_col is None:
        return []
    want = [c for c in ("id", "repo", "path", "func_name", "url", "code", "summary", "target") if c in avail]
    out: list[dict[str, str]] = []
    for batch in pf.iter_batches(batch_size=max(32, count * 4), columns=want):
        for r in batch.to_pylist():
            code = (r.get("code") or "").strip()
            summary = (r.get("summary") or r.get("target") or "").strip()
            if code and summary:
                out.append({
                    "id": str(r.get("id") or ""),
                    "repo": str(r.get("repo") or ""),
                    "func_name": str(r.get("func_name") or ""),
                    "code": code,
                    "summary": summary,
                    "target": str(r.get("target") or summary),
                })
                if len(out) >= count:
                    return out
    return out


def verify_training_dataset(cfg: dict, splits: tuple[str, ...] = ("train", "validation")) -> dict[str, dict[str, Any]]:
    """Fast guard before training: ensure required processed splits exist and hold valid non-empty rows."""
    proc_dir = resolve(cfg["dataset"]["processed_dir"])
    info: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for s in splits:
        res = _inspect_processed_split(proc_dir / f"{s}.parquet")
        info[s] = res
        if res.get("error"):
            errors.append(res["error"])
        elif res["valid_rows"] <= 0:
            errors.append(f"{s}.parquet contains no valid rows.")
    if errors:
        raise ValueError("Dataset invalide ou vide pour l'entraînement : " + " | ".join(errors))
    return info


def diagnose(cfg: dict | None = None, sample_count: int = 5, include_raw_content: bool = False) -> dict[str, Any]:
    """Run a full diagnostic on raw and processed CodeSearchNet-Python datasets."""
    cfg = cfg or load_config()
    raw_folder = raw_dir(cfg)
    proc_dir = resolve(cfg["dataset"]["processed_dir"])
    stats_file = REPORTS / "dataset_statistics.json"
    stats = read_json(stats_file) or {}

    errors: list[str] = []
    raw_info: dict[str, Any] = {"available": False, "path": str(raw_folder), "files": 0, "rows": 0,
                                "columns": [], "problems": []}
    if raw_folder.exists() and parquet_files(raw_folder):
        try:
            rep = validate_files(raw_folder, check_content=True if include_raw_content else True)
            raw_info = {"available": rep["valid"], "path": str(raw_folder), "files": len(rep["files"]),
                        "rows": rep["rows"], "columns": rep["columns"], "problems": rep["problems"],
                        "size_bytes": sum(f["size"] for f in rep["files"])}
            if rep["problems"]:
                errors.extend(f"raw: {p}" for p in rep["problems"])
        except Exception as exc:
            raw_info["problems"] = [str(exc)]
            errors.append(f"raw: {exc}")
    else:
        raw_info["problems"] = [f"Raw dataset directory missing or empty: {raw_folder}"]
        errors.append(raw_info["problems"][0])

    splits_info: dict[str, dict[str, Any]] = {}
    for s in SPLITS:
        sp = _inspect_processed_split(proc_dir / f"{s}.parquet")
        splits_info[s] = sp
        if sp.get("error"):
            errors.append(f"processed/{s}: {sp['error']}")

    train_n = splits_info["train"]["valid_rows"]
    val_n = splits_info["validation"]["valid_rows"]
    test_n = splits_info["test"]["valid_rows"]
    valid_examples = train_n + val_n + test_n
    processed_rows_total = sum(splits_info[s]["rows"] for s in SPLITS)
    empty_in_processed = sum(splits_info[s]["empty_rows"] for s in SPLITS)

    raw_rows = raw_info["rows"] or stats.get("raw_rows") or stats.get("input_rows") or processed_rows_total
    removed_from_stats = int(stats.get("invalid_samples", 0)) + int(stats.get("duplicates_removed", 0))
    removed_examples = max(removed_from_stats, max(0, raw_rows - valid_examples)) if raw_rows else empty_in_processed

    columns = splits_info["train"]["columns"] or splits_info["validation"]["columns"] or splits_info["test"]["columns"]
    samples = _sample_examples(proc_dir / "train.parquet", count=sample_count)
    if not samples and val_n > 0:
        samples = _sample_examples(proc_dir / "validation.parquet", count=sample_count)

    valid = valid_examples > 0 and train_n > 0 and val_n > 0 and test_n > 0 and not any(
        splits_info[s].get("error") for s in SPLITS
    )

    return {
        "dataset": cfg["dataset"]["hf_id"],
        "checked_at": now(),
        "valid": valid,
        "errors": errors,
        "raw": raw_info,
        "total_examples": int(raw_rows),
        "processed_rows": int(processed_rows_total),
        "valid_examples": int(valid_examples),
        "removed_examples": int(removed_examples),
        "invalid_samples": int(stats.get("invalid_samples", 0)),
        "duplicates_removed": int(stats.get("duplicates_removed", 0)),
        "empty_processed_rows": int(empty_in_processed),
        "train_examples": int(train_n),
        "validation_examples": int(val_n),
        "test_examples": int(test_n),
        "columns": columns,
        "splits": splits_info,
        "samples": samples,
    }


def _print_human(rep: dict[str, Any]) -> None:
    print(f"Dataset              : {rep['dataset']}")
    print(f"Statut               : {'VALIDE' if rep['valid'] else 'INVALIDE / VIDE'}")
    print(f"Total d'exemples     : {rep['total_examples']:,} (bruts)")
    print(f"Exemples valides     : {rep['valid_examples']:,}")
    print(f"Exemples supprimés   : {rep['removed_examples']:,} "
          f"(invalides={rep['invalid_samples']:,}, doublons={rep['duplicates_removed']:,})")
    print(f"Train                : {rep['train_examples']:,}")
    print(f"Validation           : {rep['validation_examples']:,}")
    print(f"Test                 : {rep['test_examples']:,}")
    print(f"Colonnes (raw)       : {rep['raw'].get('columns')}")
    print(f"Colonnes (processed) : {rep['columns']}")
    if rep["errors"]:
        print("\nErreurs détectées :")
        for e in rep["errors"]:
            print(f"  - {e}")
    print(f"\nExemples réels ({len(rep['samples'])}) :")
    for idx, ex in enumerate(rep["samples"], 1):
        snippet = "\n    ".join(ex["code"].splitlines()[:6])
        print(f"\n[{idx}] {ex['repo']} :: {ex['func_name']} (id={ex['id']})")
        print(f"  code:\n    {snippet}")
        print(f"  summary: {ex['summary']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Diagnose raw and processed CodeSearchNet-Python datasets.")
    ap.add_argument("--samples", type=int, default=5, help="Number of real examples to display (default: 5)")
    ap.add_argument("--json", action="store_true", help="Output diagnostic report as JSON")
    args = ap.parse_args()
    rep = diagnose(load_config(), sample_count=args.samples)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        _print_human(rep)
    if not rep["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
