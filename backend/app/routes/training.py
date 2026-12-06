"""Fine-tuning: configuration, hardware check, dry-run / training process, logs and checkpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app.schemas.api import TrainingStartRequest
from app.services import training_service as ts

router = APIRouter(prefix="/api/training", tags=["training"])


@router.get("/config")
def get_config():
    return {"config": ts.read_config(), "base_models": ts.BASE_MODELS}


@router.put("/config")
def put_config(body: dict[str, Any]):
    try:
        return {"config": ts.update_config(body)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/resources")
def resources():
    return ts.resources()


@router.post("/start")
def start(body: TrainingStartRequest):
    try:
        return ts.job.start(body.dry_run)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/stop")
def stop():
    return ts.job.stop()


@router.get("/status")
def status():
    return {**ts.status(), "output": ts.job.output[-60:], "prepare_report": ts.prepare_report()}


@router.get("/logs")
def logs(tail: int = 200):
    return ts.logs(min(tail, 2000))


@router.get("/checkpoints")
def checkpoints():
    return ts.checkpoints()
