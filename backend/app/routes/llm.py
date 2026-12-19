"""Local models trained in this project: availability, default generation mode, playground, run log.

No Ollama and no external LLM API: DocGen (Transformer trained from scratch) and the Qwen2.5-Coder-0.5B LoRA
adapter fine-tuned on CodeSearchNet are loaded in-process from models/.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analyzers.engine import analyze_source
from app.database.models import LLMRun
from app.database.session import get_db
from app.generators.markdown import render_function_doc
from app.schemas.api import LLMSelectRequest, LLMTestRequest
from app.services.history import log_event, runtime_settings, update_runtime_settings
from app.services.llm_documenter import DocGenDocumenter, LocalDocumenter
from app.services.local_model_service import availability as local_availability

router = APIRouter(prefix="/api/llm", tags=["llm"])
EXT = {"python": "py", "javascript": "js", "typescript": "ts", "java": "java"}


def local_models() -> list[dict]:
    """The project's own models, with whether their weights are present in models/."""
    av = local_availability()
    return [
        {"id": "docgen:scratch", "mode": "docgen", "available": av["docgen"],
         "label": "DocGen — Transformer entraîné from scratch", "path": "models/docgen"},
        {"id": "local:finetuned", "mode": "finetuned", "available": av["base"] and av["finetuned"],
         "label": f"{av['base_model']} + adaptateur LoRA (CodeSearchNet)", "path": "models/finetuned"},
        {"id": "local:base", "mode": "local_base", "available": av["base"],
         "label": f"{av['base_model']} d'origine (comparaison)", "path": "models/base"},
    ]


@router.get("/status")
def status(db: Session = Depends(get_db)):
    rt = runtime_settings(db)
    models = local_models()
    by_mode = {m["mode"]: m for m in models}
    mode = rt["generation_mode"]
    return {"generation_mode": mode, "mode_ready": mode == "static" or by_mode.get(mode, {}).get("available", False),
            "models": models, "local_models": local_availability()}


@router.get("/models")
def models():
    return local_models()


@router.post("/select")
def select_model(body: LLMSelectRequest, db: Session = Depends(get_db)):
    updates = body.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(400, "Nothing to update.")
    rt = update_runtime_settings(db, updates)
    log_event(db, "settings", "LLM selection updated: " + ", ".join(f"{k}={v}" for k, v in updates.items()))
    return rt


@router.post("/test")
def test(body: LLMTestRequest, db: Session = Depends(get_db)):
    started = time.perf_counter()
    mod = analyze_source(body.code, f"snippet.{EXT[body.language]}", body.language)
    if mod.parse_error:
        raise HTTPException(400, f"The code could not be parsed: {mod.parse_error}")
    md = mod.to_dict()
    fns = md["functions"] + [m for c in md["classes"] for m in c["methods"]]
    if not fns:
        raise HTTPException(400, "No function or method found in the code.")
    fn = fns[0]
    documenter = DocGenDocumenter() if body.model == "docgen:scratch" else LocalDocumenter(finetuned=body.model == "local:finetuned")
    desc = documenter.describe_function(fn, body.language, body.code)
    db.add(LLMRun(model=body.model, task="playground_function", prompt_chars=len(body.code), duration_ms=desc.duration_ms,
                  success=0 if desc.error else 1, error=desc.error))
    db.commit()
    if desc.error:
        raise HTTPException(502, desc.error)
    doc = render_function_doc(fn, body.language, summary=desc.summary, param_descriptions=desc.params,
                              return_description=desc.returns, raise_descriptions=desc.raises)
    return {"markdown": doc, "static_markdown": render_function_doc(fn, body.language), "json_valid": True,
            "summary": desc.summary, "rejected": desc.rejected, "duration_ms": desc.duration_ms,
            "total_ms": round((time.perf_counter() - started) * 1000, 1), "function": fn["name"]}


@router.get("/runs")
def runs(db: Session = Depends(get_db)):
    rows = db.scalars(select(LLMRun).order_by(LLMRun.id.desc()).limit(100))
    return [{"id": r.id, "model": r.model, "task": r.task, "duration_ms": r.duration_ms, "success": bool(r.success),
             "error": r.error, "created_at": r.created_at} for r in rows]
