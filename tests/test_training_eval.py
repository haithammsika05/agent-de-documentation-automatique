"""Training safeguards (resource check, config validation, honest status), prompt encoding and evaluation metrics."""

from __future__ import annotations

import shutil

import pytest

from app.services import training_service as ts
from training.scripts import evaluate as ev
from training.scripts.common import load_config
from training.scripts.summarizer import clean_generation, messages


def test_resource_check_shape():
    res = ts.resources()
    for key in ("can_train", "blockers", "warnings", "alternatives", "gpu", "device", "packages", "ram_gb", "disk_free_gb"):
        assert key in res
    assert res["can_train"] == (not res["blockers"])
    if not res["gpu"]["cuda_available"]:
        assert res["device"] == "cpu" and res["warnings"]


def test_real_training_refused_without_resources(monkeypatch):
    monkeypatch.setattr(ts, "resources", lambda: {"can_train": False, "blockers": ["no disk"], "alternatives": ["x"]})
    out = ts.TrainingJob().start(dry_run=False)
    assert out == {"started": False, "refused": True, "blockers": ["no disk"], "alternatives": ["x"]}


def test_training_args_forwarded(monkeypatch):
    seen = {}
    monkeypatch.setattr(ts, "resources", lambda: {"can_train": True})
    job = ts.TrainingJob()
    monkeypatch.setattr(job, "launch", lambda args: seen.setdefault("args", args) and {"started": True})
    job.start(dry_run=False, max_samples=64, epochs=2)
    assert seen["args"] == ["--max-samples", "64", "--epochs", "2"]
    seen.clear()
    job.start(dry_run=False, max_samples=64, full=True)
    assert seen["args"] == ["--full"]


@pytest.fixture
def temp_config(tmp_path, monkeypatch):
    cfg = tmp_path / "config.yaml"
    shutil.copy(ts.config_path(), cfg)
    monkeypatch.setattr(ts, "config_path", lambda: cfg)
    return cfg


@pytest.mark.parametrize("updates", [
    {"training": {"learning_rate": 0.5}},
    {"training": {"epochs": 0}},
    {"training": {"max_train_samples": 2}},
    {"training": {"device": "tpu"}},
    {"lora": {"r": 7}},
    {"dataset": {"hf_id": "other/dataset"}},   # the dataset is not editable from the API
    {"unknown_key": 1},
])
def test_config_validation_rejects_bad_values(temp_config, updates):
    before = temp_config.read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        ts.update_config(updates)
    assert temp_config.read_text(encoding="utf-8") == before


def test_config_update_persists(temp_config):
    cfg = ts.update_config({"lora": {"r": 8}, "training": {"epochs": 2, "max_train_samples": None}})
    assert cfg["lora"]["r"] == 8 and cfg["training"]["epochs"] == 2 and cfg["training"]["max_train_samples"] is None
    assert ts.read_config()["lora"]["alpha"] == cfg["lora"]["alpha"]  # deep merge keeps other keys


def test_config_uses_codesearchnet_only():
    cfg = load_config()
    assert cfg["dataset"]["hf_id"] == "khemprogrammer/code-search-net-python"


def test_training_api(client):
    st = client.get("/api/training/status").json()
    assert "state" in st and "process_running" in st
    assert isinstance(client.get("/api/training/loss").json(), list)
    models = client.get("/api/training/models").json()
    assert set(models) == {"base", "finetuned"}
    if models["finetuned"]["available"]:  # a promoted adapter always carries its validation record
        card = models["finetuned"]["model_card"]
        assert card["finetuned_eval_loss"] < card["base_eval_loss"]
    assert client.put("/api/training/config", json={"dataset": {}}).status_code == 400


# ------------------------------------------------------------------ prompt / generation

def test_prompt_contains_code_and_instruction():
    cfg = load_config()
    msgs = messages("def f(): pass", cfg)
    assert msgs[0]["role"] == "system" and cfg["prompt"]["instruction"] in msgs[1]["content"]
    assert "def f(): pass" in msgs[1]["content"]


def test_tokenization_and_dataloader_masking():
    cfg = load_config()
    from training.scripts.summarizer import LazyEncodedDataset, base_available, base_model_dir, collate

    if not base_available(cfg):
        pytest.skip("Base model not downloaded")
    from torch.utils.data import DataLoader
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(str(base_model_dir(cfg)))
    rows = [
        {"code": "def add_numbers(a, b):\n    return a + b", "summary": "Returns the sum of two numbers."},
        {"code": "def greet(name):\n    return f'Hello {name}'", "summary": "Return a greeting message."},
    ]
    ds = LazyEncodedDataset(rows, tok, cfg)
    batch = next(iter(DataLoader(ds, batch_size=2, collate_fn=collate(tok))))
    assert batch["input_ids"].shape == batch["attention_mask"].shape == batch["labels"].shape
    assert (batch["labels"] == -100).any() and (batch["labels"] != -100).any()


def test_clean_generation_keeps_first_sentence():
    assert clean_generation("Returns the sum. It also logs.\nMore") == "Returns the sum."
    assert clean_generation("```python\n```") == ""
    assert clean_generation('  "Adds two numbers"  ') == "Adds two numbers"


# ------------------------------------------------------------------ metrics

def test_metrics_perfect_and_disjoint():
    assert ev.rouge_l("Return the sum.", "Return the sum.") == pytest.approx(1.0)
    assert ev.bleu("return the sum of two numbers", "return the sum of two numbers") == pytest.approx(1.0)
    assert ev.rouge_l("alpha beta", "gamma delta") == 0.0
    assert ev.bleu("", "x") == 0.0
    assert ev.exact_match("Return the sum.", "return the SUM") and not ev.exact_match("a", "b")


def test_aggregate():
    m = ev.aggregate(["Return x.", ""], ["Return x.", "Compute y."], [1.0, 3.0])
    assert m["n"] == 2 and m["exact_match"] == 0.5 and m["empty_rate"] == 0.5 and m["mean_inference_sec"] == 2.0


def test_evaluation_api(client):
    assert client.get("/api/evaluation/status").json()["process_running"] in (True, False)
    latest = client.get("/api/evaluation/latest").json()
    if latest.get("results"):
        assert latest["results"]["finetuned"]["status"] in {"completed", "not_available", "failed"}
    assert isinstance(client.get("/api/evaluation/predictions").json(), list)
