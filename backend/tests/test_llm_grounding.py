"""Tests unitaires pour le client Ollama par défaut et la vérification anti-hallucination."""

from __future__ import annotations

from typing import Any

import httpx

from app.analyzer.ast_analyzer import analyze_python_source
from app.core.config import Settings
from app.generator.grounding import build_module_inventory, verify_text_grounding
from app.generator.llm_agent import LLMAgent
from app.rag.retriever import ProjectRAG


def test_settings_defaults_to_ollama(monkeypatch) -> None:
    """Vérifie qu'Ollama est le fournisseur par défaut avec URL et modèle configurables."""
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "ollama"
    assert settings.effective_ollama_base_url == "http://localhost:11434"
    assert settings.llm_model == "qwen2.5-coder:7b"

    monkeypatch.setenv("OLLAMA_URL", "http://ollama:11434/api/generate")
    settings2 = Settings(_env_file=None)
    assert settings2.effective_ollama_base_url == "http://ollama:11434"


def test_grounding_rejects_hallucinated_symbols() -> None:
    """Vérifie que `verify_text_grounding` rejette les symboles et fichiers inventés."""
    mod = analyze_python_source(
        "def compute_tax(amount: float) -> float:\n    return amount * 0.2\n",
        "billing/tax.py",
    )
    inv = build_module_inventory(mod)

    ok_report = verify_text_grounding(
        "La fonction `compute_tax` calcule la taxe [billing/tax.py:1-2].",
        inv,
    )
    assert ok_report.is_grounded is True
    assert ok_report.unknown_identifiers == []
    assert ok_report.valid_citations == ["[billing/tax.py:1-2]"]

    bad_report = verify_text_grounding(
        "La fonction `invented_secret_fn` dans [ghost/module.py:99] supprime la base.",
        inv,
    )
    assert bad_report.is_grounded is False
    assert "invented_secret_fn" in bad_report.unknown_identifiers
    assert "[ghost/module.py:99]" in bad_report.invalid_citations


def test_llm_agent_ollama_success_and_hallucination_fallback(monkeypatch) -> None:
    """Vérifie l'appel Ollama mocké et le repli déterministe si le LLM hallucine."""
    mod = analyze_python_source(
        "def hello(name: str) -> str:\n    return f'hi {name}'\n",
        "pkg/greet.py",
    )

    class _FakeResp:
        def __init__(self, payload: dict[str, Any]) -> None:
            self._payload = payload

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._payload

    # Cas 1 : réponse Ollama valide et sourcée
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *args, **kwargs: _FakeResp(
            {"response": "Le module `pkg/greet.py` expose `hello` [pkg/greet.py:1-2]."}
        ),
    )
    agent = LLMAgent(Settings(_env_file=None, llm_provider="ollama"))
    desc = agent.describe_module(mod)
    assert "hello" in desc.summary
    assert desc.grounding_score == 1.0
    assert "[pkg/greet.py:1-2]" in desc.citations

    # Cas 2 : réponse Ollama contenant un symbole halluciné -> repli déterministe
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *args, **kwargs: _FakeResp(
            {"response": "Utilise `fabricated_func` dans [fake.py:5]."}
        ),
    )
    desc_fallback = agent.describe_module(mod)
    assert "fabricated_func" not in desc_fallback.summary
    assert "pkg/greet.py" in desc_fallback.summary


def test_llm_agent_handles_ollama_unreachable(monkeypatch) -> None:
    """Vérifie le repli propre sans exception si le serveur Ollama est arrêté."""

    def _raise_connect(*args, **kwargs):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "post", _raise_connect)
    mod = analyze_python_source("def ping() -> bool:\n    return True\n", "ping.py")
    agent = LLMAgent(Settings(_env_file=None, llm_provider="ollama"))
    desc = agent.describe_module(mod)
    assert "ping.py" in desc.summary
    assert agent._ollama_unreachable is True


def test_rag_uses_ollama_when_available(monkeypatch, tmp_path) -> None:
    """Vérifie la synthèse RAG via Ollama avec citation de fichier source."""
    demo = tmp_path / "svc.py"
    demo.write_text("def verify_token(token: str) -> bool:\n    return bool(token)\n", encoding="utf-8")
    rag = ProjectRAG()
    rag.index_project(tmp_path, [{"path": "svc.py", "is_relevant": True}])

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"response": "La fonction verify_token est définie dans [svc.py:1-2]."}

    monkeypatch.setattr(httpx, "post", lambda *args, **kwargs: _FakeResp())
    agent = LLMAgent(Settings(_env_file=None, llm_provider="ollama"))
    res = rag.ask("Où est verify_token ?", agent=agent)
    assert "svc.py" in res["answer"]
    assert len(res["sources"]) == 1
