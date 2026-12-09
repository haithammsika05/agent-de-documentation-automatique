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


class LocalDocumenter:
    """Documentation component backed by the local Qwen2.5-Coder-0.5B model, original or fine-tuned on
    CodeSearchNet-Python.

    The model was trained on *function -> one-sentence description* pairs, so it only writes descriptions of
    Python code it is shown (functions, methods, classes, modules, endpoint handlers).  Every technical fact
    (signatures, parameters, types, endpoints) still comes from static analysis, and the README / project
    description is composed from the module descriptions it produced - fine-tuning on function-level data does
    not teach repository-level README writing.
    """

    def __init__(self, finetuned: bool) -> None:
        self.finetuned = finetuned
        self.model = "local:finetuned" if finetuned else "local:base"
        self.module_summaries: list[tuple[str, str]] = []

    def _describe(self, code: str, instruction: str | None = None) -> LLMDescriptions:
        import textwrap

        from app.services.local_model_service import get_summarizer
        from training.scripts.preprocess import clean_code

        out = LLMDescriptions()
        try:
            summarizer, use_adapter = get_summarizer(self.finetuned)
            prepared, _ = clean_code(textwrap.dedent(code))  # same input format as training (docstring removed)
            text, sec = summarizer.generate(prepared or code, use_adapter=use_adapter, instruction=instruction)
            out.duration_ms = round(sec * 1000, 1)
            out.summary = _clean(text)
        except Exception as exc:  # model missing, out of memory ... -> static fallback
            out.error = f"{type(exc).__name__}: {exc}"
        return out

    def describe_function(self, fn: dict, language: str, code: str) -> LLMDescriptions:
        if language != "python" or not code.strip():
            return LLMDescriptions()
        return self._describe(code)

    def describe_class(self, cls: dict, language: str, code: str) -> LLMDescriptions:
        if language != "python" or not code.strip():
            return LLMDescriptions()
        out = self._describe(code, "Describe in one sentence the responsibility of the following Python class.")
        if out.error:
            return out
        lines = code.splitlines()
        for meth in cls.get("methods", [])[:6]:
            a, b = meth.get("start_line", 0) - cls.get("start_line", 0), meth.get("end_line", 0) - cls.get("start_line", 0)
            if a <= 0 or b >= len(lines):
                continue
            d = self._describe("\n".join(lines[a:b + 1]))
            out.duration_ms += d.duration_ms
            if d.summary:
                out.method_summaries[meth["name"]] = d.summary
        return out

    def describe_text(self, kind: str, facts: dict, code: str = "") -> LLMDescriptions:
        if kind == "software project":
            if not self.module_summaries:
                return LLMDescriptions()
            parts = [f"`{path}`: {summary}" for path, summary in self.module_summaries[:6]]
            return LLMDescriptions(summary=_clean("Main modules - " + " ".join(parts)))
        path = str(facts.get("path") or facts.get("handler") or "")
        if not code.strip() or (path and not path.endswith(".py") and kind == "module"):
            return LLMDescriptions()
        out = self._describe(code, f"Describe in one sentence what the following Python {kind} does.")
        if kind == "module" and out.summary:
            self.module_summaries.append((path, out.summary))
        return out
