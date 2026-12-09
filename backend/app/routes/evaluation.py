"""Evaluation: original vs fine-tuned model on the CodeSearchNet test partition."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.api import EvaluationRequest
from app.services import evaluation_service as es
from app.services.history import log_event, runtime_settings

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/latest")
def latest():
    return es.latest_report() or {"available": False}


@router.get("/predictions")
def predictions(limit: int = 50):
    return es.predictions(min(max(limit, 1), 1000))


@router.get("/report")
def report():
    return {"markdown": es.markdown_report()}


@router.post("/run", status_code=202)
def run(body: EvaluationRequest, db: Session = Depends(get_db)):
    rt = runtime_settings(db)
    try:
        st = es.start(body.num_samples, body.ollama_model, rt["ollama_base_url"], body.skip_loss)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    log_event(db, "evaluation", f"Evaluation started (samples={body.num_samples or 'config'}, "
                                f"ollama={body.ollama_model or 'no'})")
    return st


@router.get("/status")
def status():
    return es.status()


@router.post("/stop")
def stop():
    return es.eval_job.stop()
