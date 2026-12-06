"""Step 6a — Export the splits to Alpaca format (instruction / input / output).

splits/{train,validation,test}.jsonl → processed/alpaca/{split}.json (+ a JSONL variant for streaming loaders)
"""

from __future__ import annotations

import argparse

from dataset.scripts.common import PROCESSED, SPLITS, read_jsonl, write_json, write_jsonl


def to_alpaca(r: dict) -> dict:
    return {"instruction": r["instruction"], "input": r["input"], "output": r["output"], "id": r["id"],
            "task_type": r["task_type"], "language": r["language"]}


def main() -> None:
    argparse.ArgumentParser(description="Export splits to Alpaca format").parse_args()
    out = PROCESSED / "alpaca"
    for split in ("train", "validation", "test"):
        rows = [to_alpaca(r) for r in read_jsonl(SPLITS / f"{split}.jsonl")]
        write_json(out / f"{split}.json", rows)
        write_jsonl(out / f"{split}.jsonl", rows)
        print(f"alpaca/{split}: {len(rows)}")


if __name__ == "__main__":
    main()
