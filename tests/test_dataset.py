"""CodeSearchNet-Python raw download (a DocGen source): caching, network errors, file validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from training.scripts import download_dataset as dl
from training.scripts.common import load_config

CFG = load_config()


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
