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


class _ObjectDocumenter:
    """Shared logic: classes (and their methods) and endpoint handlers are described from their code; modules and
    the project are summarised from their analysed contents, without a model call (DocGen is trained on single
    functions and classes).  Subclasses implement ``_describe``."""

    model = ""

    def __init__(self) -> None:
        self.module_summaries: list[tuple[str, str]] = []

    def _describe(self, code: str, instruction: str | None = None) -> LLMDescriptions:
        raise NotImplementedError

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
        if not code.strip():
            return LLMDescriptions()
        return self._describe(code, f"Describe in one sentence what the following Python {kind} does.")

    def describe_module(self, path: str, classes: list[str], functions: list[str]) -> LLMDescriptions:
        """Factual summary: what the module defines, never what a single one of its functions does."""
        parts = [f"{label} {', '.join(f'`{n}`' for n in names[:5])}" + (f" and {len(names) - 5} more" if len(names) > 5 else "")
                 for label, names in (("classes" if len(classes) > 1 else "class", classes),
                                      ("functions" if len(functions) > 1 else "function", functions)) if names]
        if not parts:
            return LLMDescriptions()
        out = LLMDescriptions(summary=f"Defines the {' and the '.join(parts)}.")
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


class DocGenDocumenter(_ObjectDocumenter):
    """Documentation component backed by DocGen, the encoder-decoder Transformer trained from scratch in this
    project (training/docgen) on CodeSearchNet + Code2Doc + the Python Code Docstring AST Corpus.

    It writes a summary plus Args / Returns / Raises descriptions for Python functions, methods and classes.
    Parameters or exceptions the model names but that are absent from the analysed code are discarded and
    reported in ``rejected`` (grounding check).  READMEs and module/architecture pages are composed by the
    existing generators from these per-object descriptions: the model is trained on object-level documentation.
    """

    def __init__(self) -> None:
        super().__init__()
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
            if name in declared:
                out.raises[name] = desc
            else:
                out.rejected.append(f"exception '{name}' not raised in the code")
        return out
