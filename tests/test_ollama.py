"""OllamaService with a faked HTTP layer: tests never need a real Ollama server."""

from __future__ import annotations

import httpx
import pytest

from app.services import ollama_service as osvc
from app.services.ollama_service import (
    InvalidLLMOutput,
    OllamaModelNotFound,
    OllamaService,
    OllamaTimeout,
    OllamaUnavailable,
    extract_json,
)

URL = "http://ollama.test"


class FakeResponse:
    def __init__(self, status: int = 200, data: dict | None = None, text: str = "") -> None:
        self.status_code, self._data, self.text = status, data or {}, text

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("GET", URL), response=None)


def test_extract_json_variants():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('Here:\n```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}
    assert extract_json('Sure! {"ok": true} hope it helps') == {"ok": True}
    with pytest.raises(InvalidLLMOutput):
        extract_json("no json at all")


def test_status_and_models(monkeypatch):
    def fake_get(url, timeout=None):
        if url.endswith("/api/version"):
            return FakeResponse(data={"version": "0.31.1"})
        return FakeResponse(data={"models": [{"name": "qwen2.5-coder:7b", "size": 4_700_000_000,
                                              "details": {"family": "qwen2", "parameter_size": "7.6B", "quantization_level": "Q4_K_M"}}]})

    monkeypatch.setattr(osvc.httpx, "get", fake_get)
    svc = OllamaService(URL)
    st = svc.status()
    assert st["reachable"] and st["server_version"] == "0.31.1"
    [m] = svc.list_models()
    assert m["name"] == "qwen2.5-coder:7b" and m["quantization"] == "Q4_K_M"
    assert svc.has_model("qwen2.5-coder:7b") and not svc.has_model("docuagent-coder")


def test_unreachable_server(monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(osvc.httpx, "get", boom)
    monkeypatch.setattr(osvc.httpx, "post", boom)
    svc = OllamaService(URL)
    assert svc.status()["reachable"] is False
    with pytest.raises(OllamaUnavailable):
        svc.list_models()
    with pytest.raises(OllamaUnavailable):
        svc.generate("m", "p")


def test_generate_errors(monkeypatch):
    monkeypatch.setattr(osvc.httpx, "post", lambda *a, **k: FakeResponse(404))
    with pytest.raises(OllamaModelNotFound, match="ollama pull"):
        OllamaService(URL).generate("missing", "p")

    def slow(*a, **k):
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(osvc.httpx, "post", slow)
    with pytest.raises(OllamaTimeout):
        OllamaService(URL).generate("m", "p")


def test_generate_json_retries_once(monkeypatch):
    answers = iter(["not json", '{"summary": "ok"}'])
    prompts = []

    def fake_post(url, json=None, timeout=None):
        prompts.append(json["prompt"])
        assert json["format"] == "json"
        return FakeResponse(data={"response": next(answers), "eval_count": 10, "eval_duration": 1_000_000_000})

    monkeypatch.setattr(osvc.httpx, "post", fake_post)
    res = OllamaService(URL).generate_json("m", "describe", required_keys=["summary"])
    assert res.parsed == {"summary": "ok"} and res.tokens_per_sec == 10.0
    assert len(prompts) == 2 and "previous answer was invalid" in prompts[1]


def test_generate_json_missing_keys_fails(monkeypatch):
    monkeypatch.setattr(osvc.httpx, "post", lambda *a, **k: FakeResponse(data={"response": '{"x": 1}'}))
    with pytest.raises(InvalidLLMOutput, match="Missing keys"):
        OllamaService(URL).generate_json("m", "p", required_keys=["summary"], retries=0)


def test_llm_api_without_ollama(client):
    st = client.get("/api/llm/status").json()
    assert st["reachable"] is False and st["model_count"] == 0
    assert client.get("/api/llm/models").status_code == 503


def test_static_generation_works_without_ollama(client, shop_project):
    r = client.post(f"/api/projects/{shop_project['id']}/docs/generate", json={"mode": "static"})
    assert r.status_code == 200
