"""DocumentationGenerator: produces every documentation artefact for an analysed project.

Modes: ``static`` (analysis only), ``ollama`` (model served by Ollama writes descriptions), ``local_base``
(local Qwen2.5-Coder-0.5B, original weights), ``finetuned`` (the same model + the LoRA adapter fine-tuned on
CodeSearchNet-Python; falls back to a fine-tuned model registered in Ollama when no local adapter exists). Results are *proposals*: they are stored in the DB and
in ``data/outputs/<project>``; they are written into the project only through ``apply_documents``
after validation, with a backup of the previous files.
"""

from __future__ import annotations

import io
import shutil
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import GeneratedDocument, LLMRun
from app.generators.architecture import build_architecture
from app.generators.markdown import (
    has_valid_markdown_structure,
    parse_function_doc,
    render_class_doc,
    render_endpoint_doc,
    render_function_doc,
    render_module_doc,
)
from app.generators.openapi import build_openapi, to_json, to_yaml, validate_openapi
from app.generators.readme import generate_readme, merge_readme, unified_diff
from app.services.history import log_event, runtime_settings
from app.services.llm_documenter import LLMDocumenter, LocalDocumenter, code_excerpt
from app.services.local_model_service import availability as local_availability
from app.services.ollama_service import OllamaError, OllamaService
from app.services.project_service import get_project, latest_analysis

FILENAMES = {
    "readme": "README.md", "modules": "MODULES.md", "functions": "FUNCTIONS.md", "classes": "CLASSES.md",
    "api": "API.md", "openapi_json": "openapi.json", "openapi_yaml": "openapi.yaml", "architecture": "ARCHITECTURE.md",
}
APPLICABLE = {"readme", "openapi_json", "openapi_yaml", "architecture", "api"}


def output_dir(project_id: str) -> Path:
    return get_settings().output_dir / project_id


def _check_function_grounding(md: str, fn: dict) -> list[str]:
    parsed = parse_function_doc(md)
    expected = [p["name"] for p in fn["params"]]
    got = [p["name"] for p in parsed["params"]]
    return [] if got == expected else [f"{fn['qualname']}: documented parameters {got} != code {expected}"]


def generate_documents(db: Session, project_id: str, mode: str | None = None, model: str | None = None,
                       max_llm_items: int | None = None) -> dict[str, Any]:
    proj = get_project(db, project_id)
    analysis_row = latest_analysis(db, project_id)
    if analysis_row is None:
        raise ValueError("The project must be analysed before generating documentation.")
    a = analysis_row.result
    rt = runtime_settings(db)
    mode = mode or rt["generation_mode"]
    if mode not in {"static", "ollama", "local_base", "finetuned"}:
        raise ValueError(f"Unknown generation mode: {mode}")
    model_name = None
    documenter: LLMDocumenter | LocalDocumenter | None = None
    warnings: list[str] = []
    local = local_availability()
    if mode == "local_base" or (mode == "finetuned" and local["finetuned"] and not model):
        # local Qwen2.5-Coder-0.5B: original weights, or + the LoRA adapter fine-tuned on CodeSearchNet-Python
        if not local["base"]:
            raise ValueError("The local base model is not downloaded (models/base).")
        documenter = LocalDocumenter(finetuned=mode == "finetuned")
        model_name = documenter.model
    elif mode != "static":
        # Ollama: the configured model, or a fine-tuned model exported to GGUF and registered in Ollama
        model_name = model or (rt["ollama_finetuned_model"] if mode == "finetuned" else rt["ollama_model"])
        svc = OllamaService(rt["ollama_base_url"], rt["ollama_timeout_sec"])
        try:
            if not svc.has_model(model_name):
                raise OllamaError(f"Model '{model_name}' is not installed in Ollama"
                                  + (" and no validated adapter exists in models/finetuned (train a model first)."
                                     if mode == "finetuned" else "."))
        except OllamaError as exc:
            raise ValueError(str(exc)) from exc
        documenter = LLMDocumenter(model_name, svc)
    budget = max_llm_items if max_llm_items is not None else rt["max_llm_items"]
    root = Path(a["root"])
    source_cache: dict[str, str] = {}

    def source(path: str) -> str:
        if path not in source_cache:
            try:
                source_cache[path] = (root / path).read_text(encoding="utf-8", errors="replace")
            except OSError:
                source_cache[path] = ""
        return source_cache[path]

    llm_calls = 0
    llm_ms = 0.0

    def use_llm() -> bool:
        return documenter is not None and llm_calls < budget

    def record(task: str, desc) -> None:
        nonlocal llm_calls, llm_ms
        llm_calls += 1
        llm_ms += desc.duration_ms
        db.add(LLMRun(model=model_name or "", task=task, duration_ms=desc.duration_ms, success=0 if desc.error else 1, error=desc.error))
        if desc.error:
            warnings.append(f"LLM ({task}): {desc.error}")
        for r in desc.rejected:
            warnings.append(f"LLM output rejected ({task}): {r}")

    validation: dict[str, list[str]] = {k: [] for k in FILENAMES}
    func_parts = ["# Functions", ""]
    class_parts = ["# Classes", ""]
    module_parts = ["# Modules", ""]
    # undocumented items first so the LLM budget goes where it helps most
    for m in a["modules"]:
        lang = m["language"]
        func_parts.append(f"## Module `{m['path']}`\n")
        if not m["functions"]:
            func_parts.append("_No top-level functions._\n")
        for fn in sorted(m["functions"], key=lambda f: bool(f.get("docstring"))):
            kwargs: dict[str, Any] = {}
            if use_llm():
                d = documenter.describe_function(fn, lang, code_excerpt(source(m["path"]), fn["start_line"], fn["end_line"]))
                record(f"function {fn['qualname']}", d)
                kwargs = {"summary": d.summary, "param_descriptions": d.params, "return_description": d.returns, "raise_descriptions": d.raises}
            md = render_function_doc(fn, lang, heading_level=3, **kwargs)
            validation["functions"] += _check_function_grounding(md, fn)
            func_parts.append(md)
        for cls in m["classes"]:
            kwargs = {}
            if use_llm():
                d = documenter.describe_class(cls, lang, code_excerpt(source(m["path"]), cls["start_line"], cls["end_line"]))
                record(f"class {cls['name']}", d)
                kwargs = {"summary": d.summary, "method_summaries": d.method_summaries}
            class_parts.append(f"<sub>`{m['path']}:{cls['start_line']}`</sub>\n")
            class_parts.append(render_class_doc(cls, lang, **kwargs))
            for meth in cls["methods"]:
                class_parts.append(render_function_doc(meth, lang, heading_level=3))
        summary = None
        if use_llm() and not m.get("docstring") and (m["functions"] or m["classes"]):
            d = documenter.describe_text("module", {"path": m["path"], "classes": [c["name"] for c in m["classes"]],
                                                    "functions": [f["signature"] for f in m["functions"]]}, source(m["path"])[:3000])
            record(f"module {m['path']}", d)
            summary = d.summary
        module_parts.append(render_module_doc(m, summary=summary, include_details=False))
    if len(class_parts) == 2:
        class_parts.append("_No classes detected._")

    api_parts = ["# API reference", ""]
    for ep in a["endpoints"]:
        summary = None
        if use_llm() and not ep.get("summary"):
            d = documenter.describe_text("REST endpoint", {k: ep[k] for k in ("method", "path", "handler", "path_params", "query_params", "body", "responses")},
                                         code_excerpt(source(ep["file"]), ep["line"], ep["line"] + 40))
            record(f"endpoint {ep['method']} {ep['path']}", d)
            summary = d.summary
        api_parts.append(render_endpoint_doc(ep, summary=summary))
    if not a["endpoints"]:
        api_parts.append("_No REST endpoint was detected in this project._")

    spec, oa_warnings = build_openapi(a["project_name"], a["endpoints"], a["modules"])
    warnings += oa_warnings
    validation["openapi_json"] = validation["openapi_yaml"] = validate_openapi(spec)

    arch = build_architecture(a["modules"], a["dependencies"], a["endpoints"])
    arch_md = arch["explanation"] + "\n## Diagram\n\n```mermaid\n" + arch["mermaid"] + "\n```\n"
    description = None
    if documenter is not None:
        d = documenter.describe_text("software project", {"name": a["project_name"], "summary": a["summary"],
                                                           "layers": {k: v[:6] for k, v in arch["layers"].items()},
                                                           "endpoints": [f"{e['method']} {e['path']}" for e in a["endpoints"][:30]],
                                                           "packages": [p["name"] for p in a["dependencies"]["external_packages"][:15]]})
        record("project description", d)
        description = d.summary
    readme_generated = generate_readme(a, description=description)
    existing_readme = next((v for k, v in a.get("existing_docs", {}).items() if k.lower() == "readme.md"), None)
    readme_merged = merge_readme(existing_readme, readme_generated)

    contents = {
        "readme": readme_merged,
        "modules": "\n".join(module_parts),
        "functions": "\n".join(func_parts),
        "classes": "\n".join(class_parts),
        "api": "\n".join(api_parts),
        "openapi_json": to_json(spec),
        "openapi_yaml": to_yaml(spec),
        "architecture": arch_md,
    }
    for kind, text in contents.items():
        if kind.startswith("openapi"):
            continue
        if not has_valid_markdown_structure(text.replace("<!-- docuagent:start -->", "").replace("<!-- docuagent:end -->", "")):
            validation[kind].append("Markdown structure check failed.")

    out = output_dir(project_id) / "docs"
    out.mkdir(parents=True, exist_ok=True)
    db.execute(delete(GeneratedDocument).where(GeneratedDocument.project_id == project_id))
    for kind, text in contents.items():
        (out / FILENAMES[kind]).write_text(text, encoding="utf-8")
        db.add(GeneratedDocument(project_id=project_id, kind=kind, filename=FILENAMES[kind], content=text, mode=mode,
                                 model=model_name, valid=0 if validation[kind] else 1, validation_errors=validation[kind]))
    proj.status = "documented"
    db.commit()
    log_event(db, "generation", f"Documentation generated for '{proj.name}' ({mode}{' / ' + model_name if model_name else ''})",
              project_id, {"mode": mode, "model": model_name, "llm_calls": llm_calls, "llm_ms": round(llm_ms, 1),
                           "warnings": warnings[:50], "invalid": [k for k, v in validation.items() if v]})
    return {"project_id": project_id, "mode": mode, "model": model_name, "llm_calls": llm_calls,
            "llm_time_ms": round(llm_ms, 1), "warnings": warnings, "validation": validation,
            "documents": [{"kind": k, "filename": FILENAMES[k], "valid": not validation[k]} for k in contents]}


def list_documents(db: Session, project_id: str) -> list[GeneratedDocument]:
    return list(db.scalars(select(GeneratedDocument).where(GeneratedDocument.project_id == project_id).order_by(GeneratedDocument.id)))


def get_document(db: Session, project_id: str, kind: str) -> GeneratedDocument | None:
    return db.scalars(select(GeneratedDocument).where(GeneratedDocument.project_id == project_id, GeneratedDocument.kind == kind)).first()


def preview_apply(db: Session, project_id: str, kinds: list[str]) -> list[dict[str, Any]]:
    proj = get_project(db, project_id)
    root = Path(proj.root_path)
    previews = []
    for kind in kinds:
        doc = get_document(db, project_id, kind)
        if doc is None:
            continue
        target = root / ("docs/" + doc.filename if kind in {"architecture", "api"} else doc.filename)
        old = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else ""
        previews.append({"kind": kind, "target": target.relative_to(root).as_posix(), "exists": target.is_file(),
                         "valid": bool(doc.valid), "errors": doc.validation_errors, "diff": unified_diff(old, doc.content, doc.filename)})
    return previews


def apply_documents(db: Session, project_id: str, kinds: list[str]) -> dict[str, Any]:
    """Write validated documents into the project, backing up any file that is replaced."""
    proj = get_project(db, project_id)
    root = Path(proj.root_path)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    backup = output_dir(project_id) / "backups" / stamp
    written, refused = [], []
    for kind in kinds:
        if kind not in APPLICABLE:
            refused.append({"kind": kind, "reason": "This document type is not written into the project."})
            continue
        doc = get_document(db, project_id, kind)
        if doc is None:
            refused.append({"kind": kind, "reason": "Not generated yet."})
            continue
        if not doc.valid:
            refused.append({"kind": kind, "reason": "Validation failed: " + "; ".join(doc.validation_errors)})
            continue
        target = root / ("docs/" + doc.filename if kind in {"architecture", "api"} else doc.filename)
        if target.is_file():
            (backup / target.relative_to(root)).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, backup / target.relative_to(root))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc.content, encoding="utf-8")
        written.append(target.relative_to(root).as_posix())
    if written:
        log_event(db, "apply", f"{len(written)} documentation file(s) written into '{proj.name}'", project_id,
                  {"written": written, "backup": str(backup) if backup.exists() else None})
    return {"written": written, "refused": refused, "backup": str(backup) if backup.exists() else None}


def export_zip(db: Session, project_id: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for doc in list_documents(db, project_id):
            zf.writestr(doc.filename, doc.content)
    return buf.getvalue()


def timed(fn, *args, **kwargs):  # small helper used by routes
    t = time.perf_counter()
    res = fn(*args, **kwargs)
    return res, round((time.perf_counter() - t) * 1000, 1)
