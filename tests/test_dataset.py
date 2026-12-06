"""Dataset pipeline: validation, deduplication, leakage-free split and consistency of the built dataset."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from dataset.scripts.deduplicate_dataset import deduplicate
from dataset.scripts.split_dataset import leakage, split
from dataset.scripts.validate_dataset import validate_row

DATASET = Path(__file__).resolve().parents[1] / "dataset"

GOOD_FN = {
    "id": "T1", "task_type": "function_documentation", "language": "python", "framework": None,
    "instruction": "Generate technical documentation for the given Python function.",
    "input": "def add(a: int, b: int = 1) -> int:\n    \"\"\"Add two numbers.\"\"\"\n    return a + b\n",
    "output": "## `add`\n\n**Signature:** `def add(a: int, b: int = 1) -> int`\n\nAdd two numbers.\n\n"
              "### Parameters\n\n| Name | Type | Default | Description |\n|---|---|---|---|\n"
              "| `a` | `int` | — | unknown |\n| `b` | `int` | `1` | unknown |\n\n### Returns\n\n`int` — unknown\n",
    "difficulty": "easy", "source": "synthetic", "verified": False, "license": "MIT", "provenance": {}, "group_keys": ["g1"],
}


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def test_valid_function_example_passes():
    assert validate_row(dict(GOOD_FN)) == []


def test_hallucinated_parameter_is_rejected():
    bad = dict(GOOD_FN, output=GOOD_FN["output"].replace("| `b` | `int` | `1` | unknown |", "| `b` | `int` | `1` | unknown |\n| `c` | `str` | — | unknown |"))
    assert validate_row(bad)


def test_missing_fields_rejected():
    assert validate_row({k: v for k, v in GOOD_FN.items() if k != "output"})


def test_drift_example_must_be_json():
    bad = dict(GOOD_FN, task_type="drift_detection", output="not json")
    assert validate_row(bad)


def test_deduplicate_removes_near_duplicates():
    a = dict(GOOD_FN, id="A")
    b = dict(GOOD_FN, id="B", input=GOOD_FN["input"].replace("add", "plus"))  # same code, renamed identifier
    c = dict(GOOD_FN, id="C", input="class Z:\n    def run(self, items, limit):\n        return [i for i in items if i][:limit]\n")
    kept, dups = deduplicate([a, b, c])
    assert [r["id"] for r in kept] == ["A", "C"] and [r["id"] for r in dups] == ["B"]


def test_split_has_no_leakage():
    rows = []
    for i in range(60):
        task = ["function_documentation", "api_documentation", "drift_detection"][i % 3]
        rows.append(dict(GOOD_FN, id=f"R{i}", task_type=task, input=f"def f{i}(): pass", group_keys=[f"group{i // 3}"]))
    splits = split(rows, seed=1)
    assert sum(len(v) for v in splits.values()) == 60
    assert leakage(splits)["ok"]
    where = {r["id"]: name for name, rs in splits.items() for r in rs}
    for g in range(20):
        assert len({where[f"R{i}"] for i in range(g * 3, g * 3 + 3)}) == 1


@pytest.mark.skipif(not (DATASET / "splits" / "train.jsonl").exists(), reason="dataset not built")
def test_built_dataset_is_consistent():
    splits = {s: read_jsonl(DATASET / "splits" / f"{s}.jsonl") for s in ("train", "validation", "test")}
    validated = read_jsonl(DATASET / "processed" / "validated.jsonl")
    ids = [r["id"] for rs in splits.values() for r in rs]
    assert len(ids) == len(set(ids)) == len(validated)
    assert all(r["verified"] for r in validated)
    assert leakage(splits)["ok"]
    stats = json.loads((DATASET / "reports" / "statistics.json").read_text(encoding="utf-8"))
    assert stats["final_verified"] == len(validated)
    # honesty: the report must not claim the 1 500 target unless it is really reached
    assert stats["target_reached"] == (len(validated) >= 1500)
    tasks = Counter(r["task_type"] for r in validated)
    for rs in splits.values():
        assert set(Counter(r["task_type"] for r in rs)) == set(tasks)
    for r in validated[:50]:
        assert validate_row({k: v for k, v in r.items() if k != "validation"}) == []


def test_dataset_api(client):
    stats = client.get("/api/dataset/stats")
    assert stats.status_code == 200
    page = client.get("/api/dataset/examples", params={"stage": "verified", "page_size": 5}).json()
    assert "items" in page or isinstance(page, dict)
    assert client.get("/api/dataset/examples", params={"stage": "nope"}).status_code == 400
    assert client.get("/api/dataset/examples/DOES-NOT-EXIST").status_code == 404
    assert client.post("/api/dataset/import", files={"file": ("x.txt", b"{}", "text/plain")}).status_code == 400
    assert client.get("/api/dataset/export", params={"split": "bogus"}).status_code == 400
