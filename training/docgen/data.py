"""Loading prepared JSONL splits, per-source sampling and length-bucketed batching."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Iterator

from training.docgen.ast_features import build_input
from training.scripts.common import resolve


def model_input(rec: dict[str, Any], use_ast: bool, max_ast_words: int | None = None) -> str:
    meta = {**rec["ast"], "kind": rec["kind"], "signature": rec["signature"]}
    return build_input(meta, rec["code"], use_ast=use_ast, max_ast_words=max_ast_words)


def load_split(cfg: dict, split: str, caps: dict[str, int | None] | None, seed: int) -> list[dict[str, Any]]:
    """Read ``<output.dir>/<split>.jsonl`` keeping at most ``caps[source]`` rows per source (reservoir sampling,
    deterministic for a given seed).  Only the fields needed for training / evaluation are kept in memory."""
    path = resolve(cfg["output"]["dir"]) / f"{split}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run `python -m training.docgen.prepare` first.")
    caps = caps or {}
    rng = random.Random(seed)
    keep: dict[str, list[dict]] = {}
    seen: dict[str, int] = {}
    use_ast = cfg["training"].get("use_ast", True)
    max_ast_words = cfg["training"].get("max_ast_words")
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            rec = json.loads(line)
            src = rec["source"]
            cap = caps.get(src)
            if cap == 0:
                continue
            item = {"id": rec["id"], "source": src, "repo_group": rec["repo_group"], "kind": rec["kind"],
                    "signature": rec["signature"], "name": rec["name"],
                    "params": [p["name"].lstrip("*") for p in rec["ast"]["params"]],
                    "input": model_input(rec, use_ast, max_ast_words), "target": rec["target"]}
            n = seen.get(src, 0)
            seen[src] = n + 1
            bucket = keep.setdefault(src, [])
            if cap is None or n < cap:
                bucket.append(item)
            else:
                j = rng.randint(0, n)
                if j < cap:
                    bucket[j] = item
    rows = [r for src in sorted(keep) for r in keep[src]]
    rng.shuffle(rows)
    return rows


def bucketed_batches(lengths: list[int], batch_size: int, rng: random.Random, chunk: int = 50) -> Iterator[list[int]]:
    """Shuffle, then sort by length inside chunks of ``batch_size * chunk`` examples to limit padding."""
    idx = list(range(len(lengths)))
    rng.shuffle(idx)
    batches = []
    for start in range(0, len(idx), batch_size * chunk):
        part = sorted(idx[start:start + batch_size * chunk], key=lambda i: lengths[i])
        batches.extend(part[i:i + batch_size] for i in range(0, len(part), batch_size))
    rng.shuffle(batches)
    yield from batches


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
