"""DependencyAnalyzer: internal module graph + external packages (imports and manifests)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from app.analyzers.base import ModuleInfo

STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"typing", "__future__"}
NODE_BUILTINS = {"fs", "path", "http", "https", "os", "crypto", "url", "util", "events", "stream", "child_process", "zlib", "assert", "buffer", "net", "querystring"}


def _python_resolve(module: ModuleInfo, imp_module: str, index: dict[str, str]) -> str | None:
    if imp_module.startswith("."):
        level = len(imp_module) - len(imp_module.lstrip("."))
        pkg_parts = module.module_name.split(".")
        if not module.path.endswith("__init__.py"):
            pkg_parts = pkg_parts[:-1]
        base = pkg_parts[: len(pkg_parts) - (level - 1)] if level > 1 else pkg_parts
        rest = imp_module.lstrip(".")
        candidate = ".".join([*base, *([rest] if rest else [])])
    else:
        candidate = imp_module
    parts = candidate.split(".")
    for i in range(len(parts), 0, -1):  # longest known prefix, also allow src/ layouts
        key = ".".join(parts[:i])
        if key in index:
            return index[key]
    return None


def _js_resolve(module: ModuleInfo, spec: str, files: set[str]) -> str | None:
    if not spec.startswith("."):
        return None
    base = module.path.rsplit("/", 1)[0] if "/" in module.path else ""
    norm: list[str] = []
    for p in f"{base}/{spec}".split("/"):
        if p in {"", "."}:
            continue
        if p == "..":
            if norm:
                norm.pop()
        else:
            norm.append(p)
    stem = "/".join(norm)
    for ext in ("", ".js", ".ts", ".jsx", ".tsx", ".mjs", "/index.js", "/index.ts"):
        if stem + ext in files:
            return stem + ext
    return None


def external_package(module: ModuleInfo, imp_module: str) -> str | None:
    if module.language == "python":
        if imp_module.startswith("."):
            return None
        top = imp_module.split(".")[0]
        return None if top in STDLIB else top
    if module.language in {"javascript", "typescript"}:
        if imp_module.startswith(".") or imp_module.startswith("node:") or imp_module in NODE_BUILTINS:
            return None
        return "/".join(imp_module.split("/")[:2]) if imp_module.startswith("@") else imp_module.split("/")[0]
    if module.language == "java":
        if imp_module.startswith(("java.", "javax.")):
            return None
        return ".".join(imp_module.split(".")[:3])
    return None


def manifest_dependencies(root: Path, files: list[str]) -> dict[str, list[str]]:
    deps: dict[str, list[str]] = {}
    for rel in files:
        name = rel.rsplit("/", 1)[-1]
        path = root / rel
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if name == "requirements.txt":
            deps[rel] = [re.split(r"[<>=!~\[; ]", ln.strip())[0] for ln in text.splitlines()
                         if ln.strip() and not ln.strip().startswith(("#", "-"))]
        elif name == "package.json":
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                continue
            deps[rel] = sorted({*data.get("dependencies", {}), *data.get("devDependencies", {})})
        elif name == "pom.xml":
            deps[rel] = re.findall(r"<artifactId>([^<]+)</artifactId>", text)[1:]
        elif name == "pyproject.toml":
            block = re.search(r"dependencies\s*=\s*\[(.*?)\]", text, re.S)
            if block:
                deps[rel] = [re.split(r"[<>=!~\[; ]", d.strip().strip("'\""))[0] for d in block.group(1).split(",") if d.strip()]
    return deps


def analyze_dependencies(modules: list[ModuleInfo], root: Path | None = None, config_files: list[str] | None = None) -> dict:
    py_index: dict[str, str] = {}
    for m in modules:
        if m.language == "python":
            py_index[m.module_name] = m.path
            for prefix in ("src.", "app.", "lib."):
                if m.module_name.startswith(prefix):
                    py_index.setdefault(m.module_name[len(prefix):], m.path)
    java_index = {m.module_name: m.path for m in modules if m.language == "java"}
    files = {m.path for m in modules}
    edges: list[dict] = []
    external: dict[str, int] = {}
    for m in modules:
        targets: set[str] = set()
        for imp in m.imports:
            target = None
            if m.language == "python":
                target = _python_resolve(m, imp.module, py_index)
                if target is None and imp.names:
                    for n in imp.names:
                        t = _python_resolve(m, f"{imp.module}.{n}" if not imp.module.endswith(".") else imp.module + n, py_index)
                        if t and t != m.path:
                            targets.add(t)
            elif m.language in {"javascript", "typescript"}:
                target = _js_resolve(m, imp.module, files)
            elif m.language == "java":
                target = java_index.get(imp.module)
            if target and target != m.path:
                targets.add(target)
            elif target is None:
                pkg = external_package(m, imp.module)
                if pkg:
                    external[pkg] = external.get(pkg, 0) + 1
        edges.extend({"source": m.path, "target": t} for t in sorted(targets))
    manifests = manifest_dependencies(root, config_files or []) if root else {}
    return {
        "internal_edges": edges,
        "external_packages": [{"name": k, "import_count": v} for k, v in sorted(external.items(), key=lambda kv: (-kv[1], kv[0]))],
        "manifests": manifests,
    }
