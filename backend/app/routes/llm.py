"""LLM & Ollama: server status, installed models, model selection, test playground, run log, Modelfile."""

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
from app.services.llm_documenter import SYSTEM_PROMPT, LLMDocumenter, LocalDocumenter
from app.services.local_model_service import availability as local_availability
from app.services.ollama_service import OllamaError, OllamaService
from app.services.training_service import modelfile

router = APIRouter(prefix="/api/llm", tags=["llm"])
EXT = {"python": "py", "javascript": "js", "typescript": "ts", "java": "java"}
LOCAL_MODELS = {"local:base", "local:finetuned"}  # Qwen2.5-Coder-0.5B original / fine-tuned on CodeSearchNet


def service(db: Session) -> OllamaService:
    rt = runtime_settings(db)
    return OllamaService(rt["ollama_base_url"], rt["ollama_timeout_sec"])


@router.get("/status")
def status(db: Session = Depends(get_db)):
    rt = runtime_settings(db)
    st = service(db).status()
    models: list[dict] = []
    if st["reachable"]:
        try:
            models = service(db).list_models()
        except OllamaError:
            pass
    names = {m["name"] for m in models}
    has = lambda n: n in names or f"{n}:latest" in names  # noqa: E731
    return {**st, "selected_model": rt["ollama_model"], "finetuned_model": rt["ollama_finetuned_model"],
            "generation_mode": rt["generation_mode"], "model_count": len(models),
            "selected_model_installed": has(rt["ollama_model"]), "finetuned_model_installed": has(rt["ollama_finetuned_model"]),
            "local_models": local_availability()}


@router.get("/models")
def models(db: Session = Depends(get_db)):
    try:
        return service(db).list_models()
    except OllamaError as exc:
        raise HTTPException(503, str(exc)) from exc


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
    svc = service(db)
    started = time.perf_counter()
    try:
        local = body.model in LOCAL_MODELS
        if body.task == "free" and local:
            raise HTTPException(400, "Local models only support the 'function' task (code -> description).")
        if body.task == "free":
            prompt = (body.prompt or "Document this code.") + f"\n\n```{body.language}\n{body.code}\n```"
            res = svc.generate(body.model, prompt, system=SYSTEM_PROMPT, temperature=body.temperature)
            out = {"text": res.text, "duration_ms": res.duration_ms, "tokens_per_sec": res.tokens_per_sec, "eval_count": res.eval_count}
            db.add(LLMRun(model=body.model, task="playground_free", prompt_chars=len(prompt), duration_ms=res.duration_ms))
            db.commit()
            return out
        mod = analyze_source(body.code, f"snippet.{EXT[body.language]}", body.language)
        if mod.parse_error:
            raise HTTPException(400, f"The code could not be parsed: {mod.parse_error}")
        md = mod.to_dict()
        fns = md["functions"] + [m for c in md["classes"] for m in c["methods"]]
        if not fns:
            raise HTTPException(400, "No function or method found in the code.")
        fn = fns[0]
        documenter = LocalDocumenter(finetuned=body.model == "local:finetuned") if local else LLMDocumenter(body.model, svc)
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
    except OllamaError as exc:
        db.add(LLMRun(model=body.model, task=f"playground_{body.task}", prompt_chars=len(body.code),
                      duration_ms=(time.perf_counter() - started) * 1000, success=0, error=str(exc)))
        db.commit()
        raise HTTPException(503, str(exc)) from exc


@router.get("/runs")
def runs(db: Session = Depends(get_db)):
    rows = db.scalars(select(LLMRun).order_by(LLMRun.id.desc()).limit(100))
    return [{"id": r.id, "model": r.model, "task": r.task, "duration_ms": r.duration_ms, "success": bool(r.success),
             "error": r.error, "created_at": r.created_at} for r in rows]


@router.get("/modelfile")
def get_modelfile():
    return modelfile()
