"""Training safeguards (resource check, honest refusal, config validation) and evaluation metrics."""

from __future__ import annotations

import json
import shutil

import pytest

from app.services import evaluation_service as ev
from app.services import training_service as ts


def test_resource_check_shape():
    res = ts.resources()
    for key in ("can_train", "blockers", "alternatives", "gpu", "packages", "ram_gb", "disk_free_gb"):
        assert key in res
    assert res["can_train"] == (not res["blockers"])
    if not res["gpu"]["cuda_available"]:
        assert not res["can_train"] and res["alternatives"]


def test_real_training_refused_without_resources(monkeypatch):
    monkeypatch.setattr(ts, "resources", lambda: {"can_train": False, "blockers": ["No CUDA GPU"], "alternatives": ["cloud"]})
    out = ts.TrainingJob().start(dry_run=False)
    assert out == {"started": False, "refused": True, "blockers": ["No CUDA GPU"], "alternatives": ["cloud"]}


def test_training_api_refuses_and_never_claims_trained(client):
    st = client.get("/api/training/status").json()
    if not client.get("/api/training/resources").json()["can_train"]:
        r = client.post("/api/training/start", json={"dry_run": False}).json()
        assert r["started"] is False and r["refused"]
        assert st.get("trained") is not True


@pytest.fixture
def temp_config(tmp_path, monkeypatch):
    cfg = tmp_path / "training_config.yaml"
    shutil.copy(ts.config_path(), cfg)
    monkeypatch.setattr(ts, "config_path", lambda: cfg)
    return cfg


@pytest.mark.parametrize("updates", [
    {"hyperparameters": {"learning_rate": 0.5}},
    {"hyperparameters": {"epochs": 0}},
    {"lora": {"r": 7}},
    {"method": "full"},
    {"unknown_key": 1},
])
def test_config_validation_rejects_bad_values(temp_config, updates):
    before = temp_config.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        ts.update_config(updates)
    assert temp_config.read_text(encoding="utf-8") == before


def test_config_update_persists(temp_config):
    cfg = ts.update_config({"lora": {"r": 8}, "hyperparameters": {"epochs": 2}})
    assert cfg["lora"]["r"] == 8 and cfg["hyperparameters"]["epochs"] == 2
    assert ts.read_config()["lora"]["alpha"] == cfg["lora"]["alpha"]  # deep merge keeps other keys


def test_prf_metric():
    assert ev.prf(set(), set()) == {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    m = ev.prf({"a", "b"}, {"a", "c"})
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5


def test_evaluation_marks_unavailable_models_not_run(tmp_path, monkeypatch):
    rows = [json.loads(ln) for ln in (ev.get_settings().dataset_dir / "splits" / "test.jsonl").read_text(encoding="utf-8").splitlines()[:12]] \
        if (ev.get_settings().dataset_dir / "splits" / "test.jsonl").exists() else None
    if not rows:
        pytest.skip("dataset not built")
    monkeypatch.setattr(ev, "eval_dir", lambda: tmp_path)
    monkeypatch.setattr(ev, "load_test_split", lambda: rows)
    rep = ev.run_evaluation(["static", "ollama_base", "finetuned"], None, "http://127.0.0.1:9", "qwen2.5-coder:7b", "docuagent-coder")
    assert rep["modes"]["static"]["status"] == "completed"
    assert rep["modes"]["static"]["metrics"]["_all"]["n"] == len(rows)
    for mode in ("ollama_base", "finetuned"):
        assert rep["modes"][mode]["status"] == "not_run" and rep["modes"][mode]["reason"]
    assert (tmp_path / "latest.json").exists() and (tmp_path / "final_report.md").exists()
    assert "not_run" in (tmp_path / "final_report.md").read_text(encoding="utf-8") or "not run" in (tmp_path / "final_report.md").read_text(encoding="utf-8").lower()
