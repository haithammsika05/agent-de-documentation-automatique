"""CodeSearchNet-Python dataset: download caching, cleaning, filtering, deduplication, split integrity, API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from training.scripts import download_dataset as dl
from training.scripts import preprocess as pp
from training.scripts.common import load_config

CFG = load_config()
PCFG = CFG["dataset"]["preprocessing"]


def raw(code: str, summary: str = "Return the sum of two numbers", partition: str = "train", **kw) -> dict:
    row = {"repo": "o/r", "path": "m.py", "func_name": "f", "code": code, "docstring": summary,
           "summary": summary, "partition": partition, "url": f"https://x/{hash(code)}"}
    row.update(kw)
    return row


FN = 'def add(a, b):\n        """Return the sum of two numbers."""\n        total = a + b\n        return total'


# ------------------------------------------------------------------ cleaning

def test_docstring_is_removed_and_indent_normalised():
    code, info = pp.clean_code(FN)
    assert info["docstring_removed"] and info["ast_ok"]
    assert '"""' not in code and "sum of two" not in code
    assert code.splitlines()[1] == "    total = a + b"


def test_python2_docstring_removed_with_regex_fallback():
    code, info = pp.clean_code('def f(x):\n    """Print x."""\n    print "x", x')
    assert info["docstring_removed"] and not info["ast_ok"]
    assert "Print x" not in code


def test_summary_cleaning_and_fallback_to_docstring():
    assert pp.build_target("apply the function to my values ; return a block", None) == \
        ("Apply the function to my values; return a block.", "summary")
    target, src = pp.build_target("", "Compute the k - nearest neighbours.\n\n:param x: input")
    assert src == "docstring" and target == "Compute the k-nearest neighbours."
    assert pp.build_target(None, None) == ("", "none")


@pytest.mark.parametrize("row, reason", [
    (raw(""), "empty_code"),
    (raw(FN, partition="weird"), "unknown_partition"),
    (raw(FN, summary="", docstring=""), "missing_summary_and_docstring"),
    (raw(FN, summary="Add.", docstring="Add."), "target_too_short"),
    (raw('def f():\n    """Only a docstring here please."""'), "empty_body"),
    (raw(FN.replace("total = a + b", "total = a + b\n" + "        x = 1\n" * 200)), "too_large"),
    (raw(FN, summary="Retourne la somme élégante des deux nombres très précisément"), "target_not_english"),
    (raw("x = 1\ny = 2", summary="Assign some values to variables", docstring=""), "not_a_function"),
])
def test_invalid_rows_rejected(row, reason):
    rec, why = pp.process_row(row, PCFG)
    assert rec is None and why == reason


def test_valid_row_keeps_metadata():
    rec, why = pp.process_row(raw(FN, repo="pandas-dev/pandas", url="https://github.com/a/b#L1"), PCFG)
    assert why == "ok"
    assert rec["repo"] == "pandas-dev/pandas" and rec["url"] == "https://github.com/a/b#L1" and rec["split"] == "train"
    assert rec["target"] == "Return the sum of two numbers."
    assert rec["target"] not in rec["code"]


def test_valid_partition_is_mapped_to_validation():
    rec, _ = pp.process_row(raw(FN, partition="valid"), PCFG)
    assert rec["split"] == "validation"


# ------------------------------------------------------------------ dedup / split integrity

def test_dedup_prefers_test_and_never_leaks_into_train():
    t, _ = pp.process_row(raw(FN, partition="test"), PCFG)
    tr, _ = pp.process_row(raw(FN.replace("total", "total  "), partition="train", url="u2"), PCFG)  # whitespace only
    tr2, _ = pp.process_row(raw(FN, partition="train", url="u3"), PCFG)
    kept, counts = pp.deduplicate({"train": [tr, tr2], "validation": [], "test": [t]})
    assert len(kept["test"]) == 1 and kept["train"] == []
    assert counts == {"within_split": 0, "cross_split": 2}


def test_run_on_synthetic_rows_writes_splits_and_statistics(tmp_path):
    rows = [raw(FN, partition="train"), raw(FN, partition="test"),
            raw(FN.replace("add", "mul").replace("+", "*"), partition="valid", summary="Multiply two numbers together"),
            raw(""), raw(FN.replace("add", "sub").replace("+", "-"), summary="Subtract one number from another")]
    stats = pp.run(CFG, rows=rows, out_dir=tmp_path / "processed", stats_file=tmp_path / "stats.json")
    assert stats["input_rows"] == 5 and stats["invalid_samples"] == 1
    assert stats["duplicates_removed"] == 1
    assert (stats["train_examples"], stats["validation_examples"], stats["test_examples"]) == (1, 1, 1)
    assert stats["total_examples"] == 3
    for s in ("train", "validation", "test"):
        assert (tmp_path / "processed" / f"{s}.parquet").exists()
    assert json.loads((tmp_path / "stats.json").read_text())["total_examples"] == 3


# ------------------------------------------------------------------ download caching

def _fake_dataset(folder: Path, rows: int = 3) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    (folder / "data").mkdir(parents=True)
    table = pa.table({c: [f"{c}{i}" for i in range(rows)] for c in dl.REQUIRED_COLUMNS})
    pq.write_table(table, folder / "data" / "train-0.parquet")


def test_download_skips_network_when_cached(tmp_path, monkeypatch):
    cfg = json.loads(json.dumps(CFG))
    cfg["dataset"]["raw_dir"] = str(tmp_path / "raw")
    calls = []

    def fake_snapshot(**kw):
        calls.append(kw)
        _fake_dataset(Path(kw["local_dir"]))

    import huggingface_hub

    monkeypatch.setattr(huggingface_hub, "snapshot_download", fake_snapshot)
    first = dl.download(cfg, progress=False)
    assert first["cached"] is False and first["rows"] == 3 and len(calls) == 1
    second = dl.download(cfg, progress=False)
    assert second["cached"] is True and len(calls) == 1  # no second download


def test_download_retries_then_reports_network_error(tmp_path, monkeypatch):
    cfg = json.loads(json.dumps(CFG))
    cfg["dataset"]["raw_dir"] = str(tmp_path / "raw")
    cfg["dataset"]["download_retries"] = 2
    import huggingface_hub

    attempts = []
    monkeypatch.setattr(huggingface_hub, "snapshot_download", lambda **kw: attempts.append(1) or (_ for _ in ()).throw(ConnectionError("offline")))
    monkeypatch.setattr(dl.time, "sleep", lambda s: None)
    with pytest.raises(dl.DownloadError, match="after 2 attempts"):
        dl.download(cfg, progress=False)
    assert len(attempts) == 2


def test_validation_detects_missing_columns(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    pq.write_table(pa.table({"code": ["x"]}), tmp_path / "a.parquet")
    rep = dl.validate_files(tmp_path)
    assert not rep["valid"] and "missing columns" in rep["problems"][0]


def test_validation_rejects_header_only_parquet(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    empty_table = pa.table({c: pa.array([], type=pa.string()) for c in dl.REQUIRED_COLUMNS})
    pq.write_table(empty_table, tmp_path / "empty.parquet")
    rep = dl.validate_files(tmp_path)
    assert not rep["valid"] and "headers only" in rep["problems"][0]


def test_preprocess_refuses_to_write_empty_dataset(tmp_path):
    with pytest.raises(RuntimeError, match="headers only|rejected"):
        pp.run(CFG, rows=[raw("")], out_dir=tmp_path / "proc", stats_file=tmp_path / "stats.json")
    assert not (tmp_path / "proc" / "train.parquet").exists()


def test_processed_rows_expose_summary_and_load_split(tmp_path):
    import pyarrow.parquet as pq

    rows = [
        raw(FN, partition="train"),
        raw(FN.replace("add", "mul").replace("+", "*"), partition="valid", summary="Multiply two numbers together"),
        raw(FN.replace("add", "sub").replace("+", "-"), partition="test", summary="Subtract one number from another"),
    ]
    out_dir = tmp_path / "processed"
    pp.run(CFG, rows=rows, out_dir=out_dir, stats_file=tmp_path / "stats.json")
    t = pq.read_table(out_dir / "train.parquet")
    assert "summary" in t.schema.names and "code" in t.schema.names
    cfg = json.loads(json.dumps(CFG))
    cfg["dataset"]["processed_dir"] = str(out_dir)
    loaded = pp.load_split(cfg, "train", limit=1)
    assert len(loaded) == 1 and loaded[0]["summary"] == "Return the sum of two numbers."


def test_training_guard_rejects_header_only_dataset(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from training.scripts.diagnose_dataset import verify_training_dataset

    proc = tmp_path / "processed"
    proc.mkdir()
    for s in ("train", "validation", "test"):
        pq.write_table(pa.table({"id": pa.array([], type=pa.string()), "code": pa.array([], type=pa.string()),
                                 "summary": pa.array([], type=pa.string())}), proc / f"{s}.parquet")
    cfg = json.loads(json.dumps(CFG))
    cfg["dataset"]["processed_dir"] = str(proc)
    with pytest.raises(ValueError, match="0 rows"):
        verify_training_dataset(cfg)


# ------------------------------------------------------------------ built dataset (when present)

PROCESSED = Path(__file__).resolve().parents[1] / CFG["dataset"]["processed_dir"]


@pytest.mark.skipif(not (PROCESSED / "test.parquet").exists(), reason="dataset not preprocessed")
def test_built_splits_have_no_overlap():
    import pyarrow.parquet as pq

    keys = {}
    for s in ("train", "validation", "test"):
        t = pq.read_table(PROCESSED / f"{s}.parquet", columns=["id", "code", "summary", "target"]).to_pylist()
        assert t and all(r["code"].strip() and r["summary"].strip() and r["target"].strip() for r in t)
        keys[s] = {pp.code_key(r["code"]) for r in t}
    assert not keys["test"] & keys["train"] and not keys["validation"] & keys["train"]
    assert not keys["test"] & keys["validation"]


# ------------------------------------------------------------------ API

def test_dataset_api(client):
    st = client.get("/api/dataset/status").json()
    assert st["name"] == "khemprogrammer/code-search-net-python"
    assert client.get("/api/dataset/stats").status_code == 200
    assert client.get("/api/dataset/examples", params={"split": "nope"}).status_code == 400
    assert client.post("/api/dataset/jobs", json={"step": "bogus"}).status_code == 422
    v = client.post("/api/dataset/verify")
    assert v.status_code == 200
    if st["processed"]:
        assert v.json()["valid"] is True and len(v.json()["samples"]) == 5
        page = client.get("/api/dataset/examples", params={"split": "test", "page_size": 3}).json()
        assert len(page["items"]) == 3 and {"code", "summary", "target", "url", "repo"} <= set(page["items"][0])
