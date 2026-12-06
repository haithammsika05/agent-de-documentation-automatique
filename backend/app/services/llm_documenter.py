"""LLM-assisted documentation: the model only writes *descriptions*; every technical fact
(names, parameters, types, HTTP methods, paths, status codes) comes from static analysis.
Any parameter/exception the model invents is discarded and reported."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from app.services.ollama_service import OllamaError, OllamaService

SYSTEM_PROMPT = (
    "You are DocuAgent, a precise software documentation assistant. You receive facts extracted by static "
    "analysis and the source code. Describe ONLY behaviour visible in the code. Never invent parameters, types, "
    "return values, exceptions, endpoints or HTTP status codes. If something cannot be deduced, write 'unknown'. "
    "Always answer with a single JSON object."
)


@dataclass
class LLMDescriptions:
    summary: str | None = None
    params: dict[str, str] = field(default_factory=dict)
    returns: str | None = None
    raises: dict[str, str] = field(default_factory=dict)
    method_summaries: dict[str, str] = field(default_factory=dict)
    rejected: list[str] = field(default_factory=list)
    duration_ms: float = 0.0
    error: str | None = None


def _clean(text: Any) -> str | None:
    if not isinstance(text, str):
        return None
    text = text.strip()
    return None if not text or text.lower() in {"unknown", "n/a", "none"} else text[:600]


def code_excerpt(source: str | None, start: int, end: int, max_lines: int = 80) -> str:
    if not source:
        return ""
    lines = source.splitlines()[max(0, start - 1) : end]
    return "\n".join(lines[:max_lines])


class LLMDocumenter:
    def __init__(self, model: str, service: OllamaService | None = None) -> None:
        self.model = model
        self.ollama = service or OllamaService()

    def _ask(self, prompt: str, required: list[str]) -> tuple[dict, float]:
        res = self.ollama.generate_json(self.model, prompt, system=SYSTEM_PROMPT, required_keys=required)
        return res.parsed, res.duration_ms

    def describe_function(self, fn: dict, language: str, code: str) -> LLMDescriptions:
        facts = {"name": fn["qualname"], "signature": fn["signature"],
                 "parameters": [{"name": p["name"], "type": p.get("type") or "unknown"} for p in fn["params"]],
                 "declared_return_type": fn.get("returns") or "unknown", "raises": fn.get("raises", []),
                 "existing_docstring": fn.get("docstring")}
        prompt = (
            f"Language: {language}\nStatic analysis facts:\n{json.dumps(facts, indent=2)}\n\nCode:\n```{language}\n{code}\n```\n\n"
            "Return JSON: {\"summary\": one or two sentences, \"params\": {<parameter name>: description}, "
            "\"returns\": description of the returned value or 'unknown', \"raises\": {<exception>: when it is raised}}. "
            "Use only the parameter names and exceptions listed in the facts."
        )
        out = LLMDescriptions()
        try:
            data, out.duration_ms = self._ask(prompt, ["summary"])
        except OllamaError as exc:
            out.error = str(exc)
            return out
        valid_params = {p["name"] for p in fn["params"]}
        out.summary = _clean(data.get("summary"))
        for k, v in (data.get("params") or {}).items():
            if k in valid_params and _clean(v):
                out.params[k] = _clean(v)  # type: ignore[assignment]
            elif k not in valid_params:
                out.rejected.append(f"invented parameter '{k}'")
        out.returns = _clean(data.get("returns"))
        for k, v in (data.get("raises") or {}).items():
            if k in fn.get("raises", []) and _clean(v):
                out.raises[k] = _clean(v)  # type: ignore[assignment]
            elif k not in fn.get("raises", []):
                out.rejected.append(f"invented exception '{k}'")
        return out

    def describe_class(self, cls: dict, language: str, code: str) -> LLMDescriptions:
        facts = {"name": cls["name"], "kind": cls.get("kind"), "bases": cls.get("bases", []),
                 "attributes": [a["name"] for a in cls.get("attributes", [])],
                 "methods": [m["signature"] for m in cls.get("methods", [])]}
        prompt = (f"Language: {language}\nFacts:\n{json.dumps(facts, indent=2)}\n\nCode:\n```{language}\n{code}\n```\n\n"
                  "Return JSON: {\"summary\": responsibility of the class, \"methods\": {<method name>: one sentence}}. "
                  "Use only the listed method names.")
        out = LLMDescriptions()
        try:
            data, out.duration_ms = self._ask(prompt, ["summary"])
        except OllamaError as exc:
            out.error = str(exc)
            return out
        names = {m["name"] for m in cls.get("methods", [])}
        out.summary = _clean(data.get("summary"))
        for k, v in (data.get("methods") or {}).items():
            if k in names and _clean(v):
                out.method_summaries[k] = _clean(v)  # type: ignore[assignment]
            elif k not in names:
                out.rejected.append(f"invented method '{k}'")
        return out

    def describe_text(self, kind: str, facts: dict, code: str = "") -> LLMDescriptions:
        """Summary for a module, an endpoint or the whole project."""
        prompt = (f"Write a factual summary of this {kind}.\nFacts:\n{json.dumps(facts, indent=2)[:6000]}\n"
                  + (f"\nCode:\n```\n{code[:4000]}\n```\n" if code else "")
                  + "Return JSON: {\"summary\": two to four sentences}. Mention only elements present in the facts.")
        out = LLMDescriptions()
        try:
            data, out.duration_ms = self._ask(prompt, ["summary"])
            out.summary = _clean(data.get("summary"))
        except OllamaError as exc:
            out.error = str(exc)
        return out
