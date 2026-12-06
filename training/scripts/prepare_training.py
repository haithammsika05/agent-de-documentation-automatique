"""Prepare the verified splits for supervised fine-tuning.

dataset/splits/{train,validation}.jsonl → training/data/{train,validation}.jsonl in chat format
(``messages`` = system / user / assistant), plus training/data/prepare_report.json with length statistics.
Only rows with ``verified: true`` are used.  Examples longer than ``max_seq_length`` (estimated, or measured with
the base model tokenizer when it is available locally) are dropped and counted.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter

from training.scripts.common import ROOT, SYSTEM_PROMPT, load_config, resolve

SPLITS = ROOT / "dataset" / "splits"


def to_messages(r: dict) -> dict:
    return {"id": r["id"], "task_type": r["task_type"], "messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{r['instruction']}\n\n{r['input']}".rstrip()},
        {"role": "assistant", "content": r["output"].rstrip()},
    ]}


def token_counter(base_model: str, use_tokenizer: bool):
    if use_tokenizer:
        try:
            from transformers import AutoTokenizer

            tok = AutoTokenizer.from_pretrained(base_model, local_files_only=True)
            return lambda text: len(tok(text)["input_ids"]), "tokenizer"
        except Exception:  # tokenizer not cached locally → estimate
            pass
    return lambda text: max(1, len(text) // 3), "estimate_chars_div_3"


def prepare(use_tokenizer: bool = True) -> dict:
    cfg = load_config()
    max_len = cfg["data"]["max_seq_length"]
    count, method = token_counter(cfg["base_model"], use_tokenizer)
    report = {"base_model": cfg["base_model"], "max_seq_length": max_len, "token_count_method": method, "splits": {}}
    targets = {"train": resolve(cfg["data"]["train_file"]), "validation": resolve(cfg["data"]["validation_file"])}
    for split, out in targets.items():
        src = SPLITS / f"{split}.jsonl"
        if not src.exists():
            raise SystemExit(f"{src} not found — run `python -m dataset.scripts.run_pipeline` first.")
        rows = [json.loads(ln) for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]
        kept, too_long, unverified, lengths = [], 0, 0, []
        for r in rows:
            if not r.get("verified"):
                unverified += 1
                continue
            m = to_messages(r)
            n = count("\n".join(x["content"] for x in m["messages"]))
            if n > max_len:
                too_long += 1
                continue
            lengths.append(n)
            kept.append(m)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps(k, ensure_ascii=False) + "\n" for k in kept), encoding="utf-8")
        lengths.sort()
        report["splits"][split] = {
            "source_rows": len(rows), "kept": len(kept), "dropped_too_long": too_long, "dropped_unverified": unverified,
            "by_task": dict(Counter(k["task_type"] for k in kept)),
            "tokens": {"min": lengths[0] if lengths else 0, "median": lengths[len(lengths) // 2] if lengths else 0,
                       "max": lengths[-1] if lengths else 0, "total": sum(lengths)},
            "file": str(out.relative_to(ROOT)),
        }
    (resolve(cfg["data"]["train_file"]).parent / "prepare_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-tokenizer", action="store_true", help="estimate token counts instead of loading the tokenizer")
    args = ap.parse_args()
    print(json.dumps(prepare(not args.no_tokenizer), indent=2))


if __name__ == "__main__":
    main()
