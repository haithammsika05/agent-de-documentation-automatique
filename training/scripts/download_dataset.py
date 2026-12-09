"""Download the CodeSearchNet-Python dataset (khemprogrammer/code-search-net-python) once and validate it.

    python -m training.scripts.download_dataset            # download if needed, then validate
    python -m training.scripts.download_dataset --force    # re-check every file against the Hub (resumes, no re-download of complete files)

The parquet files are stored in ``dataset.raw_dir`` (data/raw/code-search-net-python).  A manifest
(``download_manifest.json``) records every file with its size; when the manifest matches the files on disk the
script exits without any network access, so the ~600 MB dataset is never downloaded twice.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from training.scripts.common import load_config, now, read_json, resolve, write_json

MANIFEST = "download_manifest.json"
REQUIRED_COLUMNS = ("repo", "path", "func_name", "code", "docstring", "summary", "partition", "url")


class DownloadError(RuntimeError):
    pass


def raw_dir(cfg: dict) -> Path:
    return resolve(cfg["dataset"]["raw_dir"])


def parquet_files(folder: Path) -> list[Path]:
    return sorted(folder.rglob("*.parquet"))


def cached_manifest(cfg: dict) -> dict | None:
    """Return the manifest when every file it lists is present with the recorded size, else None."""
    folder = raw_dir(cfg)
    man = read_json(folder / MANIFEST)
    if not man or man.get("dataset") != cfg["dataset"]["hf_id"] or not man.get("files"):
        return None
    for f in man["files"]:
        p = folder / f["path"]
        if not p.exists() or p.stat().st_size != f["size"]:
            return None
    return man


def validate_files(folder: Path) -> dict[str, Any]:
    """Check that the parquet files are readable and expose the expected columns (reads metadata only)."""
    import pyarrow.parquet as pq

    files = parquet_files(folder)
    if not files:
        raise DownloadError(f"No parquet file found in {folder}.")
    total, problems, out = 0, [], []
    for p in files:
        try:
            meta = pq.ParquetFile(p)
        except Exception as exc:  # corrupted / truncated file
            problems.append(f"{p.name}: unreadable ({exc})")
            continue
        cols = set(meta.schema_arrow.names)
        missing = [c for c in REQUIRED_COLUMNS if c not in cols]
        if missing:
            problems.append(f"{p.name}: missing columns {missing}")
        rows = meta.metadata.num_rows
        if rows <= 0:
            problems.append(f"{p.name}: no rows")
        total += rows
        out.append({"path": p.relative_to(folder).as_posix(), "size": p.stat().st_size, "rows": rows})
    return {"files": out, "rows": total, "problems": problems, "valid": not problems}


def download(cfg: dict, force: bool = False, progress: bool = True) -> dict[str, Any]:
    ds = cfg["dataset"]
    folder = raw_dir(cfg)
    if not force:
        man = cached_manifest(cfg)
        if man:
            print(f"Dataset already downloaded in {folder} ({man['rows']} rows) - nothing to do.", file=sys.stderr)
            return {**man, "cached": True}
    folder.mkdir(parents=True, exist_ok=True)
    from huggingface_hub import snapshot_download

    if not progress:
        from huggingface_hub.utils import disable_progress_bars

        disable_progress_bars()
    retries = int(ds.get("download_retries", 4))
    last: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            print(f"Downloading {ds['hf_id']} (attempt {attempt}/{retries}) to {folder} ...", file=sys.stderr, flush=True)
            snapshot_download(repo_id=ds["hf_id"], repo_type="dataset", revision=ds.get("revision", "main"),
                              local_dir=str(folder), allow_patterns=["data/*.parquet", "README.md"])
            last = None
            break
        except KeyboardInterrupt:
            raise
        except Exception as exc:  # network errors, HTTP 5xx, timeouts: retry with backoff (partial files resume)
            last = exc
            wait = min(60, 5 * 2 ** (attempt - 1))
            print(f"Download failed ({type(exc).__name__}: {exc}). Retrying in {wait}s ...", file=sys.stderr, flush=True)
            if attempt < retries:
                time.sleep(wait)
    if last is not None:
        raise DownloadError(f"Could not download {ds['hf_id']} after {retries} attempts: {last}. "
                            "Check the network connection (or HF_ENDPOINT / proxy settings) and run the command again: "
                            "completed files are kept and partial ones resume.")
    report = validate_files(folder)
    if not report["valid"]:
        raise DownloadError("Downloaded files failed validation: " + "; ".join(report["problems"]))
    man = {"dataset": ds["hf_id"], "revision": ds.get("revision", "main"), "downloaded_at": now(),
           "rows": report["rows"], "files": report["files"],
           "size_bytes": sum(f["size"] for f in report["files"])}
    write_json(folder / MANIFEST, man)
    return {**man, "cached": False}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--force", action="store_true", help="re-check the files against the Hub even if the manifest is valid")
    args = ap.parse_args()
    try:
        man = download(load_config(), force=args.force)
    except DownloadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps({k: v for k, v in man.items() if k != "files"} | {"files": len(man["files"])}, indent=2))


if __name__ == "__main__":
    main()
