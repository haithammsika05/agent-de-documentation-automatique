"""Docstring parsing and normalisation into one target format.

Handles Google (``Args:``), NumPy (``Parameters`` + dashes), Sphinx (``:param x:``) and plain docstrings, both
multi-line (CodeSearchNet, Code2Doc) and whitespace-flattened (the AST corpus stores every docstring on one line).
Every docstring is rendered in the same Google-style target so the model learns a single output format::

    Summary sentence(s).
    Args:
        name (type): description
    Returns:
        description
    Raises:
        ValueError: description

Examples, doctests, notes, references and "See Also" sections are dropped from the target.
"""

from __future__ import annotations

import re
from typing import Any

SECTION_ALIASES = {
    "args": "params", "arguments": "params", "parameters": "params", "params": "params",
    "keyword args": "params", "keyword arguments": "params", "other parameters": "params", "kwargs": "params",
    "returns": "returns", "return": "returns", "yields": "returns", "yield": "returns",
    "raises": "raises", "raise": "raises", "exceptions": "raises", "except": "raises",
    "examples": "drop", "example": "drop", "notes": "drop", "note": "drop", "see also": "drop",
    "references": "drop", "warnings": "drop", "warning": "drop", "attributes": "drop", "methods": "drop",
    "todo": "drop", "usage": "drop",
}
_HEADER_WORDS = sorted(SECTION_ALIASES, key=len, reverse=True)
# A header is a known word followed by ':' / '::' or a NumPy dash underline, at a line start or after a sentence end.
HEADER_RE = re.compile(
    r"(?:(?<=\n)|^|(?<=[.!?:)\]`'\"]\s)|(?<=\s\s))\s*(" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in _HEADER_WORDS)
    + r")\s*(?:::?(?!\w)|\n?[ \t]*-{3,})",
    re.IGNORECASE,
)
SPHINX_RE = re.compile(r":(param|parameter|arg|argument|key|keyword|type|returns?|rtype|raises?|except|exception)"
                       r"(?:\s+([^:]+?))?\s*:", re.IGNORECASE)
EXC_RE = re.compile(r"(?:^|(?<=\s)|(?<=[.;,]))([A-Z][\w.]*(?:Error|Exception|Warning|Exit|Interrupt|Timeout|Fault|Failure))"
                    r"\b\s*:?\s*")
URL_HTML_RE = re.compile(r"https?://|www\.|<\s*(img|a|br|p|div|span|table)\b|&nbsp;|&lt;|&gt;", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"^\s*(todo|fixme|xxx|tbd|docstring|insert (description|docstring)|description|"
                            r"no(t)? (yet )?(implemented|documented)|deprecated\.?|see above|n/?a|none)\b[.!]?\s*$",
                            re.IGNORECASE)
# The AST corpus removed inline code references from docstrings, leaving holes such as "the Hessian of with respect
# to in ." -- a function word directly followed by punctuation or by another function word.
_FW = r"(?:of|the|to|a|an|in|with|for|from|by|on|as|at|into|than|and|or)"
HOLE_RE = re.compile(rf"\b{_FW}\s+(?:[.,;:)]|{_FW}\b\s+[.,;:)])", re.IGNORECASE)


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _clean_summary(text: str) -> str:
    text = re.split(r">>>|\.\.\s+(?:code-block|code|doctest|math|plot|testcode)::|::\s*$", text)[0]
    text = re.sub(r"\.\.\s+\w[\w-]*::[^\n]*", " ", text)        # rst directives (.. versionadded:: 1.0)
    text = re.sub(r":(?:func|meth|class|attr|obj|mod|data|exc|ref|py:\w+):`~?([^`]+)`", r"\1", text)
    text = re.sub(r"`{1,2}([^`]+)`{1,2}", r"\1", text)
    return collapse(text)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(`'\"])", text) if s]


def trim_words(text: str, max_words: int) -> str:
    """Cut at a sentence boundary when possible, otherwise at ``max_words`` words."""
    words = text.split()
    if len(words) <= max_words:
        return text
    out = ""
    for s in _sentences(text):
        if len((out + " " + s).split()) > max_words:
            break
        out = (out + " " + s).strip()
    return out or " ".join(words[:max_words])


def _split_items(text: str, names: list[str]) -> list[tuple[str, str | None, str]]:
    """Split a parameter section into (name, type, description) using the signature names as anchors."""
    found = []
    for name in names:
        bare = name.lstrip("*")
        m = re.search(r"(?:^|(?<=\s)|(?<=[.;,]))\*{0,2}" + re.escape(bare) + r"\s*(\(([^()]*(?:\([^()]*\))?[^()]*)\))?\s*:(?!:)", text)
        if m:
            found.append((m.start(), m.end(), name, m.group(2)))
    if not found:
        # Generic Google style: "name (type): desc" / "name: desc" at item starts.
        for m in re.finditer(r"(?:^|(?<=[.;]\s)|(?<=\n))\s*\*{0,2}([A-Za-z_]\w*)\s*(\(([^()]*)\))?\s*:(?!:)\s", text):
            found.append((m.start(), m.end(), m.group(1), m.group(3)))
    found.sort()
    items = []
    for i, (start, end, name, typ) in enumerate(found):
        stop = found[i + 1][0] if i + 1 < len(found) else len(text)
        desc = collapse(text[end:stop])
        if typ is None:  # NumPy "name : type Description" -> split the leading type words
            desc, typ = _numpy_type(desc)
        items.append((name, collapse(typ) if typ else None, desc))
    return items


def _numpy_type(desc: str) -> tuple[str, str | None]:
    toks = desc.split()
    if not toks:
        return desc, None
    for i, tok in enumerate(toks[:8]):
        if i > 0 and re.match(r"^[A-Z][a-z]", tok) and toks[i - 1][-1:] not in (",", "[", "("):
            return " ".join(toks[i:]), " ".join(toks[:i]).rstrip(",")
    return desc, None


def _split_raises(text: str) -> list[tuple[str, str]]:
    marks = list(EXC_RE.finditer(text))
    out = []
    for i, m in enumerate(marks):
        stop = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        out.append((m.group(1), collapse(text[m.end():stop])))
    return out


def parse_docstring(doc: str, param_names: list[str] | None = None) -> dict[str, Any]:
    """Return ``{"summary", "params": [{name,type,desc}], "returns", "raises": [{type,desc}], "style"}``."""
    doc = doc.replace("\r\n", "\n").replace("\r", "\n")
    # Flattened docstrings: "... the parameter Example:: >>> ..." -> make the "::" header detectable.
    doc = re.sub(r"(?<=[^\s.!?:])\s+((?:Examples?|Notes?|Usage|See\s+Also)\s*::)", r". \1", doc)
    names = [n for n in (param_names or []) if n not in ("self", "cls")]
    style = "plain"
    sections: dict[str, list[str]] = {"params": [], "returns": [], "raises": []}
    sphinx = list(SPHINX_RE.finditer(doc))
    heads = list(HEADER_RE.finditer(doc))
    summary_end = len(doc)
    params: list[dict[str, Any]] = []
    raises: list[dict[str, str]] = []
    if sphinx and (not heads or sphinx[0].start() < heads[0].start()):
        style = "sphinx"
        summary_end = sphinx[0].start()
        types: dict[str, str] = {}
        for i, m in enumerate(sphinx):
            stop = sphinx[i + 1].start() if i + 1 < len(sphinx) else len(doc)
            body = collapse(HEADER_RE.split(doc[m.end():stop])[0])
            field, arg = m.group(1).lower(), collapse(m.group(2) or "")
            if field in ("param", "parameter", "arg", "argument", "key", "keyword"):
                parts = arg.split()
                name = parts[-1] if parts else ""
                typ = " ".join(parts[:-1]) or None
                if name:
                    params.append({"name": name, "type": typ, "desc": body})
            elif field == "type" and arg:
                types[arg] = body
            elif field in ("returns", "return"):
                sections["returns"].append(body)
            elif field in ("raises", "raise", "except", "exception"):
                raises.append({"type": arg or "Exception", "desc": body})
        for p in params:
            p["type"] = p["type"] or types.get(p["name"])
    elif heads:
        style = "numpy" if re.search(r"-{3,}", doc[heads[0].start():heads[0].end()]) else "google"
        summary_end = heads[0].start()
        for i, m in enumerate(heads):
            stop = heads[i + 1].start() if i + 1 < len(heads) else len(doc)
            key = SECTION_ALIASES.get(collapse(m.group(1)).lower(), "drop")
            if key != "drop":
                sections[key].append(doc[m.end():stop])
        params_text = "\n".join(sections["params"])
        if params_text.strip():
            params = [{"name": n, "type": t, "desc": d} for n, t, d in _split_items(params_text, names)]
        for text in sections["raises"]:
            raises.extend({"type": t, "desc": d} for t, d in _split_raises(collapse(text)))
    summary = _clean_summary(doc[:summary_end])
    returns = collapse(" ".join(_clean_summary(t) for t in sections["returns"]))
    if style == "numpy" and returns:  # "name : type Description" -> "type: Description"
        returns = re.sub(r"^[A-Za-z_]\w*\s+:\s+", "", returns)
        desc, typ = _numpy_type(returns)
        returns = f"{typ}: {desc}" if typ and desc else returns
    for p in params:
        p["desc"] = _clean_summary(p["desc"])
    for r in raises:
        r["desc"] = _clean_summary(r["desc"])
    params = [p for p in params if p["desc"]]
    return {"summary": summary, "params": params, "returns": returns, "raises": raises, "style": style}


def render_target(parsed: dict[str, Any], max_summary_words: int = 60, max_item_words: int = 40) -> str:
    """Normalised Google-style documentation used as the training target."""
    lines = [trim_words(parsed["summary"], max_summary_words)]
    if parsed["params"]:
        lines.append("Args:")
        for p in parsed["params"]:
            typ = f" ({p['type']})" if p.get("type") else ""
            lines.append(f"    {p['name']}{typ}: {trim_words(p['desc'], max_item_words)}")
    if parsed["returns"]:
        lines.extend(["Returns:", f"    {trim_words(parsed['returns'], max_item_words)}"])
    if parsed["raises"]:
        lines.append("Raises:")
        for r in parsed["raises"]:
            lines.append(f"    {r['type']}: {trim_words(r['desc'], max_item_words)}" if r["desc"] else f"    {r['type']}")
    return "\n".join(lines)


def quality_issues(doc: str, parsed: dict[str, Any], min_summary_words: int = 3) -> list[str]:
    """Reasons to reject a docstring (empty list = acceptable)."""
    issues = []
    summary = parsed["summary"]
    if URL_HTML_RE.search(doc):
        issues.append("doc_contains_url_or_html")
    letters = [c for c in doc if c.isalpha()]
    if letters and sum(c.isascii() for c in letters) / len(letters) < 0.95:
        issues.append("non_english")
    if PLACEHOLDER_RE.match(summary) or PLACEHOLDER_RE.match(collapse(doc)):
        issues.append("placeholder_doc")
    if len(summary.split()) < min_summary_words:
        issues.append("summary_too_short")
    if len(HOLE_RE.findall(summary)) >= 2 or len(HOLE_RE.findall(render_target(parsed))) >= 3:
        issues.append("doc_stripped_references")
    return issues
