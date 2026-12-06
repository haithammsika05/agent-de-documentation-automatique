"""READMEGenerator / READMEUpdater: README built from analysis facts, merged into an existing README safely."""

from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from app.generators.docstrings import parse_docstring

START = "<!-- docuagent:start -->"
END = "<!-- docuagent:end -->"


def _read(root: Path | None, rel: str) -> str | None:
    if root is None:
        return None
    p = root / rel
    try:
        return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else None
    except OSError:
        return None


def detect_run_commands(analysis: dict, sources: dict[str, str] | None = None) -> dict[str, list[str]]:
    """Install / run commands derived only from manifests and entry files present in the project."""
    root = Path(analysis["root"]) if analysis.get("root") else None
    files = [f["path"] for f in analysis.get("files", [])]
    sources = sources or {}
    install: list[str] = []
    run: list[str] = []
    frameworks = {e["framework"] for e in analysis.get("endpoints", [])}
    for f in files:
        name = f.rsplit("/", 1)[-1]
        folder = f.rsplit("/", 1)[0] if "/" in f else ""
        prefix = f"cd {folder} && " if folder else ""
        if name == "requirements.txt":
            install.append(f"{prefix}pip install -r requirements.txt")
        elif name == "pyproject.toml":
            install.append(f"{prefix}pip install .")
        elif name == "package.json":
            install.append(f"{prefix}npm install")
            text = sources.get(f) or _read(root, f) or "{}"
            try:
                scripts = json.loads(text).get("scripts", {})
            except json.JSONDecodeError:
                scripts = {}
            for s in ("dev", "start"):
                if s in scripts:
                    run.append(f"{prefix}npm {'start' if s == 'start' else 'run dev'}")
                    break
        elif name == "pom.xml":
            text = sources.get(f) or _read(root, f) or ""
            install.append(f"{prefix}mvn install")
            if "spring-boot" in text:
                run.append(f"{prefix}mvn spring-boot:run")
        elif name in {"build.gradle", "build.gradle.kts"}:
            install.append(f"{prefix}./gradlew build")
        elif name == "manage.py":
            run.append(f"{prefix}python manage.py runserver")
    for m in analysis.get("modules", []):
        src = sources.get(m["path"]) or _read(root, m["path"]) or ""
        if "FastAPI" in frameworks and m["language"] == "python":
            fm = re.search(r"^(\w+)\s*=\s*FastAPI\(", src, re.M)
            if fm:
                run.append(f"uvicorn {m['path'].removesuffix('.py').replace('/', '.')}:{fm.group(1)} --reload")
        if "Flask" in frameworks and m["language"] == "python":
            fm = re.search(r"^(\w+)\s*=\s*Flask\(", src, re.M)
            if fm:
                run.append(f"flask --app {m['path']} run")
        if m["language"] in {"javascript", "typescript"} and re.search(r"\.listen\(", src) and not any(r.startswith(("npm", "cd")) for r in run):
            run.append(f"node {m['path']}" if m["language"] == "javascript" else f"npx ts-node {m['path']}")
    return {"install": list(dict.fromkeys(install)), "run": list(dict.fromkeys(run))}


def _structure(tree: dict, depth: int = 0, max_depth: int = 2) -> list[str]:
    lines: list[str] = []
    for child in sorted(tree.get("children", []), key=lambda c: (c["type"] != "dir", c["name"])):
        if child["type"] == "dir":
            lines.append("  " * depth + f"{child['name']}/")
            if depth + 1 < max_depth:
                lines += _structure(child, depth + 1, max_depth)
        elif depth < max_depth:
            lines.append("  " * depth + child["name"])
    return lines


def project_description(analysis: dict) -> str | None:
    for m in analysis.get("modules", []):
        name = m["path"].rsplit("/", 1)[-1]
        if name in {"main.py", "app.py", "__init__.py", "server.js", "index.js", "index.ts"} and m.get("docstring"):
            return parse_docstring(m["docstring"]).summary
    return None


def generate_readme(analysis: dict, description: str | None = None, sources: dict[str, str] | None = None) -> str:
    name = analysis.get("project_name") or "Project"
    s = analysis.get("summary", {})
    out = [f"# {name}", ""]
    desc = description or project_description(analysis)
    out += [desc or "_No project description was found in the source code. Add one to the entry module docstring._", ""]
    out += ["## Overview", "", "| Metric | Value |", "|--------|-------|",
            f"| Source files | {s.get('source_files', 0)} |", f"| Functions / methods | {s.get('functions', 0)} |",
            f"| Classes | {s.get('classes', 0)} |", f"| REST endpoints | {s.get('endpoints', 0)} |",
            f"| Documentation coverage | {s.get('doc_score', 0)} % |", ""]
    langs = analysis.get("languages", {})
    frameworks = sorted({e["framework"] for e in analysis.get("endpoints", [])})
    ext = [e["name"] for e in analysis.get("dependencies", {}).get("external_packages", [])]
    out += ["## Tech stack", ""]
    out += [f"- **Languages:** {', '.join(f'{k} ({v} files)' for k, v in langs.items()) or 'none detected'}"]
    if frameworks:
        out.append(f"- **Web frameworks:** {', '.join(frameworks)}")
    if ext:
        out.append(f"- **Imported packages:** {', '.join(f'`{e}`' for e in ext[:15])}")
    cmds = detect_run_commands(analysis, sources)
    out += ["", "## Installation", ""]
    out += (["```bash", *cmds["install"], "```"] if cmds["install"] else ["_No dependency manifest (requirements.txt, package.json, pom.xml…) was found._"])
    out += ["", "## Running", ""]
    out += (["```bash", *cmds["run"], "```"] if cmds["run"] else ["_The start command could not be determined from the source code._"])
    eps = analysis.get("endpoints", [])
    if eps:
        out += ["", "## API endpoints", "", "| Method | Path | Handler | Source |", "|--------|------|---------|--------|"]
        for e in sorted(eps, key=lambda x: (x["path"], x["method"])):
            out.append(f"| `{e['method']}` | `{e['path']}` | `{e['handler']}` | `{e['file']}:{e['line']}` |")
        out += ["", "See `openapi.yaml` / `openapi.json` for the full specification."]
    mods = analysis.get("modules", [])
    if mods:
        out += ["", "## Modules", "", "| Module | Classes | Functions | Description |", "|--------|---------|-----------|-------------|"]
        for m in mods:
            d = parse_docstring(m.get("docstring")).summary or "—"
            out.append(f"| `{m['path']}` | {len(m['classes'])} | {len(m['functions'])} | {d.replace('|', '/')} |")
    tree = analysis.get("tree")
    if tree:
        out += ["", "## Project structure", "", "```text", *_structure(tree), "```"]
    out += ["", "---", "", "_Generated by DocuAgent AI from static analysis. Sections marked as not found require manual input._"]
    return "\n".join(out) + "\n"


def merge_readme(existing: str | None, generated: str) -> str:
    """Keep hand-written content; (re)place the DocuAgent block between markers."""
    block = f"{START}\n{generated.strip()}\n{END}\n"
    if not existing or not existing.strip():
        return block
    if START in existing and END in existing:
        return re.sub(re.escape(START) + r".*?" + re.escape(END) + r"\n?", lambda _: block, existing, flags=re.S)
    return existing.rstrip() + "\n\n" + block


def unified_diff(old: str, new: str, name: str = "README.md") -> str:
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{name}", f"b/{name}"))
