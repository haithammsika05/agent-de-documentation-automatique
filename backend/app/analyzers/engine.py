"""CodeAnalyzer / AnalysisEngine: orchestrates scanner, language analyzers, API and dependency analysis."""

from __future__ import annotations

import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.analyzers.api_analyzer import (
    analyze_django_project,
    analyze_express_source,
    analyze_python_endpoints,
    analyze_spring_module,
    express_mount_prefixes,
)
from app.analyzers.base import Endpoint, ModuleInfo
from app.analyzers.dependency_analyzer import analyze_dependencies
from app.analyzers.python_analyzer import analyze_python_source
from app.analyzers.scanner import ProjectScanner, ScanResult, read_text
from app.analyzers.treesitter_analyzer import analyze_java_source, analyze_js_source


def analyze_source(source: str, rel_path: str, language: str) -> ModuleInfo:
    """Analyze one file's content (used for projects, the LLM playground and dataset verification)."""
    if language == "python":
        return analyze_python_source(source, rel_path)
    if language in {"javascript", "typescript"}:
        return analyze_js_source(source, rel_path, language)
    if language == "java":
        return analyze_java_source(source, rel_path)
    raise ValueError(f"Unsupported language: {language}")


def endpoints_for_sources(modules: list[ModuleInfo], sources: dict[str, str]) -> list[Endpoint]:
    endpoints: list[Endpoint] = []
    py_sources = {m.path: sources[m.path] for m in modules if m.language == "python"}
    js_sources = {m.path: sources[m.path] for m in modules if m.language in {"javascript", "typescript"}}
    prefixes = express_mount_prefixes(js_sources)
    for m in modules:
        src = sources[m.path]
        found: list[Endpoint] = []
        if m.language == "python":
            found = analyze_python_endpoints(src, m.path)
        elif m.language in {"javascript", "typescript"}:
            found = analyze_express_source(src, m.path, prefixes.get(m.path, ""))
        elif m.language == "java":
            found = analyze_spring_module(m, src)
        m.endpoints = found
        endpoints.extend(found)
    django = analyze_django_project(py_sources)
    for ep in django:
        for m in modules:
            if m.path == ep.file:
                m.endpoints.append(ep)
    endpoints.extend(django)
    return endpoints


def documentation_coverage(modules: list[ModuleInfo]) -> dict[str, Any]:
    total = documented = 0
    undocumented: list[str] = []
    for m in modules:
        items = [(f.qualname, f.docstring) for f in m.functions if f.visibility == "public"]
        for c in m.classes:
            items.append((c.name, c.docstring))
            items += [(f.qualname, f.docstring) for f in c.methods if f.visibility == "public" and not f.name.startswith("__")]
        for name, doc in items:
            total += 1
            if doc:
                documented += 1
            else:
                undocumented.append(f"{m.path}::{name}")
    score = round(100.0 * documented / total, 1) if total else 100.0
    return {"documented": documented, "total": total, "score": score, "undocumented": undocumented}


class CodeAnalyzer:
    def __init__(self, max_files: int = 5000, max_file_kb: int = 512) -> None:
        self.scanner = ProjectScanner(max_files=max_files, max_file_kb=max_file_kb)

    def analyze(self, root: Path) -> dict[str, Any]:
        started = time.perf_counter()
        scan: ScanResult = self.scanner.scan(root)
        sources: dict[str, str] = {}
        modules: list[ModuleInfo] = []
        errors: list[str] = []
        for f in scan.files:
            if f.kind != "source" or not f.language:
                continue
            text = read_text(Path(scan.root) / f.path)
            sources[f.path] = text
            try:
                mod = analyze_source(text, f.path, f.language)
            except Exception as exc:  # keep going: one bad file must not stop the analysis
                errors.append(f"{f.path}: {exc}")
                continue
            if mod.parse_error:
                errors.append(f"{f.path}: {mod.parse_error}")
            modules.append(mod)
        endpoints = endpoints_for_sources(modules, sources)
        config_files = [f.path for f in scan.files if f.kind == "config"]
        deps = analyze_dependencies(modules, Path(scan.root), config_files)
        coverage = documentation_coverage(modules)
        n_funcs = sum(len(m.functions) + sum(len(c.methods) for c in m.classes) for m in modules)
        docs = {f.path: read_text(Path(scan.root) / f.path) for f in scan.files if f.kind == "doc" and f.path.lower().endswith(".md")}
        openapi_files = {f.path: read_text(Path(scan.root) / f.path) for f in scan.files
                         if f.path.rsplit("/", 1)[-1] in {"openapi.json", "openapi.yaml", "openapi.yml"}}
        return {
            "root": scan.root,
            "project_name": Path(scan.root).name,
            "tree": scan.tree(),
            "files": [asdict(f) for f in scan.files],
            "skipped": scan.skipped,
            "languages": scan.languages,
            "modules": [m.to_dict() for m in modules],
            "endpoints": [asdict(e) for e in endpoints],
            "dependencies": deps,
            "coverage": coverage,
            "existing_docs": docs,
            "existing_openapi": openapi_files,
            "errors": errors,
            "summary": {
                "files": len(scan.files),
                "source_files": len(modules),
                "modules": len(modules),
                "functions": n_funcs,
                "classes": sum(len(m.classes) for m in modules),
                "endpoints": len(endpoints),
                "external_packages": len(deps["external_packages"]),
                "doc_score": coverage["score"],
                "languages": scan.languages,
            },
            "duration_sec": round(time.perf_counter() - started, 3),
        }
