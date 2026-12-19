"""Source adapters: each yields raw records in one common schema, with provenance.

Common raw record::

    {"source", "source_id", "repo", "path", "name", "language", "code", "docstring", "kind_hint",
     "original_split", "extra"}

``code`` may still contain its docstring (it is stripped during preparation); ``docstring`` is the dataset's own
docstring field when the code does not carry one (AST corpus).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Iterator

from training.scripts.common import resolve


class SourceUnavailable(RuntimeError):
    """The source's files are missing or do not have a compatible schema."""


# --------------------------------------------------------------------------- download

def download_hf(src_cfg: dict, allow_patterns: list[str] | None = None) -> Path:
    """Snapshot the pinned revision into raw_dir (skipped when the files are already present)."""
    folder = resolve(src_cfg["raw_dir"])
    wanted = src_cfg.get("files")
    if folder.exists() and ((wanted and all((folder / f).exists() for f in wanted))
                            or (not wanted and any(folder.rglob("*.parquet")))):
        return folder
    from huggingface_hub import snapshot_download

    print(f"Downloading {src_cfg['hf_id']}@{src_cfg.get('revision', 'main')} -> {folder}", file=sys.stderr, flush=True)
    snapshot_download(repo_id=src_cfg["hf_id"], repo_type="dataset", revision=src_cfg.get("revision", "main"),
                      local_dir=str(folder), allow_patterns=allow_patterns)
    return folder


# --------------------------------------------------------------------------- adapters

def ast_corpus(src_cfg: dict) -> Iterator[dict[str, Any]]:
    """Mir-2002/python_code_docstring_ast_corpus: JSON arrays with 7 string columns per row:
    library, name, source_code (docstrings/comments removed), docstring (whitespace-flattened), type
    (function|method|class), file_path (Windows separators), ast_data (flattened AST string)."""
    folder = download_hf(src_cfg)
    for fname in src_cfg["files"]:
        split = fname.rsplit(".", 1)[0]
        rows = json.loads((folder / fname).read_text(encoding="utf-8"))
        for i, r in enumerate(rows):
            yield {
                "source": "ast_corpus", "source_id": f"{split}:{i}", "repo": r["library"],
                "path": r["file_path"].replace("\\", "/"), "name": r["name"], "language": "python",
                "code": r["source_code"], "docstring": r["docstring"], "kind_hint": r["type"],
                "original_split": split, "extra": {"ast_data_original": r["ast_data"]},
            }


def codesearchnet(src_cfg: dict) -> Iterator[dict[str, Any]]:
    """khemprogrammer/code-search-net-python parquet: repo, path, func_name, code (with docstring), docstring,
    partition, url (read in batches to bound memory)."""
    import pyarrow.parquet as pq

    folder = resolve(src_cfg["raw_dir"])
    files = sorted(folder.rglob("*.parquet"))
    if not files:
        raise SourceUnavailable(f"No parquet file in {folder}: run `python -m training.scripts.download_dataset`.")
    cols = ["repo", "path", "func_name", "code", "docstring", "partition", "url"]
    for f in files:
        pf = pq.ParquetFile(f)
        missing = [c for c in cols if c not in pf.schema_arrow.names]
        if missing:
            raise SourceUnavailable(f"{f.name}: missing columns {missing}")
        for b, batch in enumerate(pf.iter_batches(batch_size=4096, columns=cols)):
            for i, r in enumerate(batch.to_pylist()):
                yield {
                    "source": "codesearchnet", "source_id": r["url"] or f"{f.stem}:{b}:{i}", "repo": r["repo"],
                    "path": r["path"], "name": r["func_name"], "language": "python", "code": r["code"],
                    "docstring": r["docstring"], "kind_hint": "method" if "." in (r["func_name"] or "") else None,
                    "original_split": r["partition"], "extra": {"url": r["url"]},
                }


def code2doc(src_cfg: dict) -> Iterator[dict[str, Any]]:
    """kaanrkaraman/code2doc parquet: function_name, function_code (docstring included), documentation, language,
    file_path, repo_name, docstring_style, quality_score, ... (5 languages)."""
    import pyarrow.parquet as pq

    folder = download_hf(src_cfg)
    for f in sorted(folder.rglob("*.parquet")):
        split = f.name.split("-")[0]
        for i, r in enumerate(pq.read_table(f).to_pylist()):
            yield {
                "source": "code2doc", "source_id": f"{split}:{i}", "repo": r["repo_name"], "path": r["file_path"],
                "name": r["function_name"], "language": (r["language"] or "").lower(), "code": r["function_code"],
                "docstring": r["documentation"], "kind_hint": None, "original_split": split,
                "extra": {"docstring_style": r.get("docstring_style"), "quality_score": r.get("quality_score")},
            }


CODE_COLUMNS = ("source", "code", "cell_source", "content", "code_cell", "text")
GROUP_COLUMNS = ("kernel_id", "notebook_id", "kernel", "notebook", "kernelversion_id", "id")


def distilkaggle(src_cfg: dict) -> Iterator[dict[str, Any]]:
    """DistilKaggle code cells (CSV or parquet placed by the user).  The schema is detected, not assumed: a code
    column among CODE_COLUMNS and a notebook id among GROUP_COLUMNS are required.  Each Python function / class
    with a docstring defined inside a code cell becomes one record; the notebook is the leakage group."""
    import ast

    folder = resolve(src_cfg["raw_dir"])
    files = sorted([*folder.rglob("*.csv"), *folder.rglob("*.parquet")]) if folder.exists() else []
    if not files:
        raise SourceUnavailable(f"no DistilKaggle file in {folder} (dataset not on the Hugging Face Hub; optional)")
    import pandas as pd

    for f in files:
        frames = [pd.read_parquet(f)] if f.suffix == ".parquet" else pd.read_csv(f, chunksize=50000)
        for chunk in frames:
            code_col = next((c for c in CODE_COLUMNS if c in chunk.columns), None)
            group_col = next((c for c in GROUP_COLUMNS if c in chunk.columns), None)
            if not code_col or not group_col:
                raise SourceUnavailable(f"{f.name}: incompatible schema, columns={list(chunk.columns)[:20]}")
            for idx, row in chunk.iterrows():
                cell = row[code_col]
                if not isinstance(cell, str) or "def " not in cell and "class " not in cell:
                    continue
                try:
                    tree = ast.parse(cell)
                except (SyntaxError, ValueError, RecursionError):
                    continue
                lines = cell.split("\n")
                for node in tree.body:
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and ast.get_docstring(node):
                        start = min([d.lineno for d in node.decorator_list] + [node.lineno])
                        yield {
                            "source": "distilkaggle", "source_id": f"{f.stem}:{idx}:{node.name}",
                            "repo": f"kaggle:{row[group_col]}", "path": f.name, "name": node.name,
                            "language": "python", "code": "\n".join(lines[start - 1: node.end_lineno]),
                            "docstring": None, "kind_hint": None, "original_split": None, "extra": {},
                        }


ADAPTERS = {"ast_corpus": ast_corpus, "codesearchnet": codesearchnet, "code2doc": code2doc, "distilkaggle": distilkaggle}


def repo_group(source: str, repo: str | None) -> str:
    """Repository key shared by all sources: ``pandas-dev/pandas`` (Code2Doc), ``pandas`` (AST corpus) and
    ``pandas-dev/pandas`` (CodeSearchNet) all map to ``pandas`` so one repository never spans two splits."""
    repo = (repo or "unknown").strip().lower()
    if repo.startswith("kaggle:"):
        return repo
    return repo.rstrip("/").split("/")[-1].removesuffix(".git") or "unknown"
