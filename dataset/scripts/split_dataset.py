"""Step 5 — Split verified examples into train / validation / test (80 / 10 / 10) without leakage.

Examples that share any ``group_keys`` entry (same authored spec rendered in several languages, same GitHub
repository, same API resource cluster…) are merged into one connected component with union-find, and a whole
component always goes to a single split.  Components are assigned greedily, largest first, to the split whose
per-task count is furthest below its target, so every task type is represented in each split.

A leakage check then verifies that no group key and no identical input appears in two splits.

processed/validated.jsonl → splits/train.jsonl, splits/validation.jsonl, splits/test.jsonl, splits/split_report.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict

from dataset.scripts.common import PROCESSED, SPLITS, read_jsonl, write_json, write_jsonl

RATIOS = {"train": 0.8, "validation": 0.1, "test": 0.1}


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def components(rows: list[dict]) -> list[list[int]]:
    uf = UnionFind(len(rows))
    owner: dict[str, int] = {}
    for i, r in enumerate(rows):
        keys = list(r.get("group_keys") or []) + [f"input:{hashlib.sha256(r['input'].encode()).hexdigest()}"]
        for k in keys:
            if k in owner:
                uf.union(owner[k], i)
            else:
                owner[k] = i
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(rows)):
        groups[uf.find(i)].append(i)
    return list(groups.values())


def split(rows: list[dict], seed: int = 42) -> dict[str, list[dict]]:
    rng = random.Random(seed)
    comps = components(rows)
    rng.shuffle(comps)
    comps.sort(key=len, reverse=True)
    task_total = Counter(r["task_type"] for r in rows)
    target = {s: {t: n * ratio for t, n in task_total.items()} for s, ratio in RATIOS.items()}
    have = {s: Counter() for s in RATIOS}
    size = Counter()
    out: dict[str, list[dict]] = {s: [] for s in RATIOS}
    total = len(rows)
    for comp in comps:
        tasks = Counter(rows[i]["task_type"] for i in comp)

        def deficit(s: str) -> float:
            if size[s] + len(comp) > RATIOS[s] * total * 1.15 + 2 and s != "train":
                return float("-inf")
            return sum((target[s][t] - have[s][t]) / max(target[s][t], 1) * n for t, n in tasks.items())

        best = max(RATIOS, key=deficit)
        for i in comp:
            out[best].append(rows[i])
        have[best].update(tasks)
        size[best] += len(comp)
    for s in out:
        out[s].sort(key=lambda r: r["id"])
    return out


def leakage(splits: dict[str, list[dict]]) -> dict:
    seen_keys: dict[str, str] = {}
    seen_inputs: dict[str, str] = {}
    key_leaks, input_leaks = [], []
    for name, rows in splits.items():
        for r in rows:
            for k in r.get("group_keys") or []:
                if seen_keys.setdefault(k, name) != name:
                    key_leaks.append(k)
            h = hashlib.sha256(r["input"].encode()).hexdigest()
            if seen_inputs.setdefault(h, name) != name:
                input_leaks.append(r["id"])
    return {"group_key_leaks": sorted(set(key_leaks)), "identical_input_leaks": input_leaks,
            "ok": not key_leaks and not input_leaks}


def main() -> None:
    ap = argparse.ArgumentParser(description="Split the verified dataset 80/10/10 without leakage")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rows = [r for r in read_jsonl(PROCESSED / "validated.jsonl") if r.get("verified")]
    parts = split(rows, args.seed)
    for name, part in parts.items():
        write_jsonl(SPLITS / f"{name}.jsonl", part)
    check = leakage(parts)
    report = {"total": len(rows), "sizes": {k: len(v) for k, v in parts.items()},
              "ratios": {k: round(len(v) / max(len(rows), 1), 3) for k, v in parts.items()},
              "by_task": {k: dict(Counter(r["task_type"] for r in v)) for k, v in parts.items()},
              "components": len(components(rows)), "leakage": check, "seed": args.seed}
    write_json(SPLITS / "split_report.json", report)
    print(json.dumps({k: report[k] for k in ("total", "sizes", "ratios", "components")} | {"leakage_ok": check["ok"]}, indent=2))
    if not check["ok"]:
        raise SystemExit("Leakage detected between splits")


if __name__ == "__main__":
    main()
