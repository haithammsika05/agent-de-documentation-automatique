"""Dataset (CodeSearchNet-Python): status, statistics, browsing, download and preprocessing jobs."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.api import DatasetJobRequest
from app.services import dataset_service as dss

router = APIRouter(prefix="/api/dataset", tags=["dataset"])


@router.get("/status")
def status():
    return dss.status()


@router.post("/verify")
def verify():
    return dss.verify()


@router.get("/stats")
def stats():
    return dss.statistics()


@router.get("/examples")
def examples(split: str = "train", q: str | None = None, page: int = 1, page_size: int = 25):
    try:
        return dss.list_examples(split, q, page, min(max(page_size, 1), 200))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/jobs", status_code=202)
def start_job(body: DatasetJobRequest):
    try:
        return dss.pipeline_runner.start(body.step, body.force)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/jobs/status")
def job_status():
    return dss.pipeline_runner.public()
