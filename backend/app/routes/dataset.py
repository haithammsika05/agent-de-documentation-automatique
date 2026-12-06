"""Dataset Manager: statistics, browsing, import/export, pipeline."""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Response, UploadFile

from app.schemas.api import PipelineRequest
from app.services import dataset_service as dss

router = APIRouter(prefix="/api/dataset", tags=["dataset"])


@router.get("/stats")
def stats():
    return dss.statistics()


@router.get("/report")
def report():
    return {"markdown": dss.quality_report()}


@router.get("/examples")
def examples(stage: str = "verified", task_type: str | None = None, language: str | None = None, source: str | None = None,
             difficulty: str | None = None, q: str | None = None, page: int = 1, page_size: int = 25):
    try:
        return dss.list_examples(stage, task_type, language, source, difficulty, q, page, min(page_size, 200))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/examples/{example_id}")
def example(example_id: str):
    r = dss.get_example(example_id)
    if r is None:
        raise HTTPException(404, "Example not found.")
    return r


@router.post("/import")
async def import_rows(file: UploadFile = File(...)):
    if not (file.filename or "").endswith(".jsonl"):
        raise HTTPException(400, "Upload a .jsonl file.")
    content = await file.read(20 * 1024 * 1024 + 1)
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "File larger than 20 MB.")
    try:
        return dss.import_jsonl(file.filename, content)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/export")
def export(format: str = "jsonl", split: str = "all"):
    if split not in {"all", "train", "validation", "test"}:
        raise HTTPException(400, "split must be all|train|validation|test")
    try:
        data, name, media = dss.export(format, split)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/pipeline/run", status_code=202)
def run_pipeline(body: PipelineRequest):
    try:
        return dss.pipeline_runner.start(body.skip_generate)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/pipeline/status")
def pipeline_status():
    return dss.pipeline_runner.public()
