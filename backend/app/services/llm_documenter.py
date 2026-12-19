"""Model-assisted documentation with the models trained in this project, run locally (no external LLM server).
The model only writes *descriptions*; every technical fact (names, parameters, types, HTTP methods, paths,
status codes) comes from static analysis. Any parameter/exception the model invents is discarded and reported."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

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


def _section_items(body: str | None) -> dict[str, str]:
    """``    name (type): description`` lines of a generated Args / Raises section -> {name: description}."""
    import re

    out: dict[str, str] = {}
    for line in (body or "").splitlines():
        m = re.match(r"\s*\**([A-Za-z_][\w.]*)\s*(?:\([^)]*\))?\s*:\s*(.*)", line)
        if m and m.group(2).strip():
            out[m.group(1)] = m.group(2).strip()
    return out


class DocGenDocumenter(LocalDocumenter):
    """Documentation component backed by DocGen, the encoder-decoder Transformer trained from scratch in this
    project (training/docgen) on CodeSearchNet + Code2Doc + the Python Code Docstring AST Corpus.

    It writes a summary plus Args / Returns / Raises descriptions for Python functions, methods and classes.
    Parameters or exceptions the model names but that are absent from the analysed code are discarded and
    reported in ``rejected`` (grounding check).  READMEs and module/architecture pages are composed by the
    existing generators from these per-object descriptions: the model is trained on object-level documentation.
    """

    def __init__(self) -> None:
        super().__init__(finetuned=False)
        self.model = "docgen:scratch"

    def _generate(self, code: str) -> tuple[dict | None, LLMDescriptions]:
        from app.services.local_model_service import get_docgen

        out = LLMDescriptions()
        try:
            res = get_docgen().document(code)
            out.duration_ms = round(res["latency_sec"] * 1000, 1)
            out.summary = _clean(res["summary"])
            return res, out
        except Exception as exc:  # model missing, unparsable snippet ... -> static fallback
            out.error = f"{type(exc).__name__}: {exc}"
            return None, out

    def _describe(self, code: str, instruction: str | None = None) -> LLMDescriptions:
        return self._generate(code)[1]

    def describe_function(self, fn: dict, language: str, code: str) -> LLMDescriptions:
        if language != "python" or not code.strip():
            return LLMDescriptions()
        res, out = self._generate(code)
        if res is None:
            return out
        real = {p["name"].lstrip("*") for p in fn.get("params", [])}
        for name, desc in _section_items(res["args"]).items():
            if name in real:
                out.params[name] = desc
            else:
                out.rejected.append(f"invented parameter '{name}'")
        out.returns = _clean(" ".join((res["returns"] or "").split()))
        declared = set(fn.get("raises") or [])
        for name, desc in _section_items(res["raises"]).items():
            if not declared or name in declared:
                out.raises[name] = desc
            else:
                out.rejected.append(f"exception '{name}' not raised in the code")
        return out
