"""Documentation generation, preview/apply, export, OpenAPI, architecture, endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.generators.architecture import build_architecture
from app.generators.openapi import build_openapi, validate_openapi
from app.routes.deps import project_or_404
from app.schemas.api import DocumentOut, GenerateRequest, KindsRequest
from app.services import documentation_service as ds
from app.services.project_service import latest_analysis

router = APIRouter(prefix="/api/projects/{project_id}", tags=["documentation"])
MEDIA = {".md": "text/markdown", ".json": "application/json", ".yaml": "application/yaml"}


def _analysis(db: Session, project_id: str) -> dict:
    project_or_404(db, project_id)
    a = latest_analysis(db, project_id)
    if a is None:
        raise HTTPException(409, "Project not analysed yet.")
    return a.result


@router.post("/docs/generate")
def generate(project_id: str, body: GenerateRequest, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    try:
        res, ms = ds.timed(ds.generate_documents, db, project_id, body.mode, body.model, body.max_llm_items)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {**res, "duration_ms": ms}


@router.get("/docs", response_model=list[DocumentOut])
def list_docs(project_id: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    out = []
    for d in ds.list_documents(db, project_id):
        o = DocumentOut.model_validate(d)
        o.size = len(d.content)
        out.append(o)
    return out


@router.get("/docs/{kind}")
def get_doc(project_id: str, kind: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    d = ds.get_document(db, project_id, kind)
    if d is None:
        raise HTTPException(404, f"Document '{kind}' not generated yet.")
    return {"kind": d.kind, "filename": d.filename, "content": d.content, "mode": d.mode, "model": d.model,
            "valid": bool(d.valid), "validation_errors": d.validation_errors, "created_at": d.created_at}


@router.get("/docs/{kind}/download")
def download_doc(project_id: str, kind: str, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    d = ds.get_document(db, project_id, kind)
    if d is None:
        raise HTTPException(404, f"Document '{kind}' not generated yet.")
    ext = "." + d.filename.rsplit(".", 1)[-1]
    return Response(d.content, media_type=MEDIA.get(ext, "text/plain"),
                    headers={"Content-Disposition": f'attachment; filename="{d.filename}"'})


@router.get("/docs-export")
def export(project_id: str, db: Session = Depends(get_db)):
    proj = project_or_404(db, project_id)
    if not ds.list_documents(db, project_id):
        raise HTTPException(404, "No documentation generated yet.")
    return Response(ds.export_zip(db, project_id), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{proj.name}_docs.zip"'})


@router.post("/docs/preview")
def preview(project_id: str, body: KindsRequest, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return ds.preview_apply(db, project_id, body.kinds)


@router.post("/docs/apply")
def apply(project_id: str, body: KindsRequest, db: Session = Depends(get_db)):
    project_or_404(db, project_id)
    return ds.apply_documents(db, project_id, body.kinds)


@router.get("/openapi")
def openapi(project_id: str, db: Session = Depends(get_db)):
    a = _analysis(db, project_id)
    spec, warnings = build_openapi(a["project_name"], a["endpoints"], a["modules"])
    errors = validate_openapi(spec)
    return {"spec": spec, "warnings": warnings, "valid": not errors, "errors": errors}


@router.get("/endpoints")
def endpoints(project_id: str, db: Session = Depends(get_db)):
    return _analysis(db, project_id)["endpoints"]


@router.get("/architecture")
def architecture(project_id: str, db: Session = Depends(get_db)):
    a = _analysis(db, project_id)
    return build_architecture(a["modules"], a["dependencies"], a["endpoints"])
