"""AI evaluation: static vs Ollama base vs fine-tuned on the test split; human ratings."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.api import EvaluationRequest, HumanRating
from app.services import evaluation_service as es
from app.services.history import log_event, runtime_settings

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/latest")
def latest():
    return es.latest_report() or {"available": False}


@router.get("/reports")
def reports():
    return es.list_reports()


@router.get("/reports/{name}")
def report(name: str):
    if not name.startswith("results_") or not name.endswith(".json") or "/" in name or "\\" in name:
        raise HTTPException(400, "Invalid report name.")
    f = es.eval_dir() / name
    if not f.exists():
        raise HTTPException(404, "Report not found.")
    return json.loads(f.read_text(encoding="utf-8"))


@router.get("/final-report")
def final_report():
    f = es.eval_dir() / "final_report.md"
    return {"markdown": f.read_text(encoding="utf-8") if f.exists() else ""}


@router.post("/run", status_code=202)
def run(body: EvaluationRequest, db: Session = Depends(get_db)):
    rt = runtime_settings(db)
    try:
        st = es.runner.start(list(body.modes), body.limit, rt["ollama_base_url"], rt["ollama_model"], rt["ollama_finetuned_model"])
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    log_event(db, "evaluation", f"Evaluation started ({', '.join(body.modes)}; limit={body.limit or 'all'})")
    return st


@router.get("/status")
def status():
    return es.runner.state


@router.post("/human")
def human(ratings: list[HumanRating]):
    return es.save_human_ratings([r.model_dump() for r in ratings])


@router.get("/human")
def human_summary():
    return es.human_summary()
