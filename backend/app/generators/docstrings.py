"""Parse existing documentation comments (Google, NumPy, Sphinx/reST, JSDoc, Javadoc)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class ParsedDoc:
    summary: str = ""
    params: dict[str, str] = field(default_factory=dict)
    param_types: dict[str, str] = field(default_factory=dict)
    returns: str | None = None
    return_type: str | None = None
    raises: dict[str, str] = field(default_factory=dict)
    style: str = "plain"


SECTION_RE = re.compile(r"^\s*(Args|Arguments|Parameters|Params|Returns?|Yields?|Raises|Exceptions?|Throws)\s*:?\s*$", re.I)


def _summary(lines: list[str]) -> str:
    out: list[str] = []
    for ln in lines:
        if not ln.strip():
            if out:
                break
            continue
        if SECTION_RE.match(ln) or ln.strip().startswith(("@", ":param", ":return", ":raises", ":type", ":rtype")):
            break
        out.append(ln.strip())
    return " ".join(out)


def parse_docstring(text: str | None) -> ParsedDoc:
    doc = ParsedDoc()
    if not text:
        return doc
    lines = text.strip("\n").splitlines()
    doc.summary = _summary(lines)

    # JSDoc / Javadoc tags
    if re.search(r"^\s*@(param|returns?|throws)", text, re.M):
        doc.style = "jsdoc"
        for m in re.finditer(r"@param\s+(?:\{([^}]*)\}\s+)?\[?([\w$.]+)(?:=[^\]]*)?\]?\s*(?:-\s*)?(.*)", text):
            name = m.group(2).split(".")[0]
            doc.params[name] = m.group(3).strip()
            if m.group(1):
                doc.param_types[name] = m.group(1).strip()
        m = re.search(r"@returns?\s+(?:\{([^}]*)\}\s*)?(.*)", text)
        if m:
            doc.return_type = m.group(1).strip() if m.group(1) else None
            doc.returns = m.group(2).strip()
        for m in re.finditer(r"@throws\s+(?:\{([^}]*)\}|([\w.]+))\s*(.*)", text):
            doc.raises[(m.group(1) or m.group(2) or "Error").strip()] = m.group(3).strip()
        return doc

    # Sphinx / reST
    if re.search(r"^\s*:(param|returns?|raises|type|rtype)", text, re.M):
        doc.style = "sphinx"
        for m in re.finditer(r":param\s+(?:([\w\[\], .|]+)\s+)?(\w+):\s*(.*)", text):
            doc.params[m.group(2)] = m.group(3).strip()
            if m.group(1):
                doc.param_types[m.group(2)] = m.group(1).strip()
        for m in re.finditer(r":type\s+(\w+):\s*(.*)", text):
            doc.param_types[m.group(1)] = m.group(2).strip()
        m = re.search(r":returns?:\s*(.*)", text)
        doc.returns = m.group(1).strip() if m else None
        m = re.search(r":rtype:\s*(.*)", text)
        doc.return_type = m.group(1).strip() if m else None
        for m in re.finditer(r":raises\s+([\w.]+):\s*(.*)", text):
            doc.raises[m.group(1)] = m.group(2).strip()
        return doc

    # NumPy style: "Parameters\n----------"
    if re.search(r"^\s*(Parameters|Returns|Raises)\s*\n\s*-{3,}", text, re.M):
        doc.style = "numpy"
        section = None
        current = None
        base = 0
        for i, ln in enumerate(lines):
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            if re.match(r"^\s*-{3,}\s*$", ln):
                continue
            if re.match(r"^\s*-{3,}\s*$", nxt):
                section = ln.strip().lower()
                base = len(ln) - len(ln.lstrip())
                current = None
                continue
            if not ln.strip():
                continue
            is_head = (len(ln) - len(ln.lstrip())) <= base
            if section == "parameters":
                m = re.match(r"^\s*(\*{0,2}\w+)\s*(?::\s*(.*))?$", ln)
                if is_head and m:
                    current = m.group(1).lstrip("*")
                    doc.params[current] = ""
                    if m.group(2):
                        doc.param_types[current] = m.group(2).replace(", optional", "").strip()
                elif current:
                    doc.params[current] = (doc.params[current] + " " + ln.strip()).strip()
            elif section in {"returns", "yields"}:
                if is_head and doc.return_type is None:
                    doc.return_type = ln.strip().split(":")[-1].strip()
                else:
                    doc.returns = ((doc.returns or "") + " " + ln.strip()).strip()
            elif section == "raises":
                if is_head:
                    current = ln.strip()
                    doc.raises[current] = ""
                elif current:
                    doc.raises[current] = (doc.raises[current] + " " + ln.strip()).strip()
        return doc

    # Google style
    if any(SECTION_RE.match(ln) for ln in lines):
        doc.style = "google"
        section = None
        current = None
        for ln in lines:
            sm = SECTION_RE.match(ln)
            if sm:
                section = sm.group(1).lower()
                current = None
                continue
            if section is None or not ln.strip():
                continue
            if section in {"args", "arguments", "parameters", "params"}:
                m = re.match(r"^\s{0,8}(\*{0,2}[\w]+)\s*(?:\(([^)]*)\))?\s*:\s*(.*)$", ln)
                if m:
                    current = m.group(1).lstrip("*")
                    doc.params[current] = m.group(3).strip()
                    if m.group(2):
                        doc.param_types[current] = m.group(2).replace(", optional", "").strip()
                elif current:
                    doc.params[current] += " " + ln.strip()
            elif section in {"returns", "return", "yields", "yield"}:
                m = re.match(r"^\s*([\w\[\], .|]+?)\s*:\s*(.*)$", ln)
                if m and doc.returns is None:
                    doc.return_type, doc.returns = m.group(1).strip(), m.group(2).strip()
                else:
                    doc.returns = ((doc.returns or "") + " " + ln.strip()).strip()
            elif section in {"raises", "exceptions", "exception", "throws"}:
                m = re.match(r"^\s*([\w.]+)\s*:\s*(.*)$", ln)
                if m:
                    current = m.group(1)
                    doc.raises[current] = m.group(2).strip()
    return doc
