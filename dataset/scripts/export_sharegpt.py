"""Step 6b — Export the splits to ShareGPT conversation format (system / human / gpt turns).

splits/{train,validation,test}.jsonl → processed/sharegpt/{split}.jsonl
"""

from __future__ import annotations

import argparse

from dataset.scripts.common import PROCESSED, SPLITS, SYSTEM_PROMPT, read_jsonl, write_jsonl


def to_sharegpt(r: dict) -> dict:
    return {"id": r["id"], "conversations": [
        {"from": "system", "value": SYSTEM_PROMPT},
        {"from": "human", "value": f"{r['instruction']}\n\n{r['input']}".rstrip()},
        {"from": "gpt", "value": r["output"].rstrip()},
    ], "task_type": r["task_type"], "language": r["language"]}


def main() -> None:
    argparse.ArgumentParser(description="Export splits to ShareGPT format").parse_args()
    for split in ("train", "validation", "test"):
        rows = [to_sharegpt(r) for r in read_jsonl(SPLITS / f"{split}.jsonl")]
        write_jsonl(PROCESSED / "sharegpt" / f"{split}.jsonl", rows)
        print(f"sharegpt/{split}: {len(rows)}")


if __name__ == "__main__":
    main()
