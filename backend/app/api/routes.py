"""Définition des routes HTTP de l'API AutoDoc AI."""

import os
import re
import shutil
import stat
import subprocess
import uuid
import zipfile
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import ValidationError

from app.models.schemas import (
    AnalyzeProjectRequest,
    AnalyzeProjectResponse,
    AskQuestionRequest,
    AskQuestionResponse,
    HealthResponse,
    ImportProjectRequest,
    ImportProjectResponse,
)
from app.services.analysis_service import AnalysisService

router = APIRouter()
service = AnalysisService()

BASE_DIR = Path(__file__).resolve().parents[2]
IMPORTS_DIR = BASE_DIR / "output" / "_imports"
IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
MAX_ZIP_BYTES = 50 * 1024 * 1024
GITHUB_URL_RE = re.compile(r"^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?$")


def _safe_extract_zip(zip_path: Path, target_dir: Path) -> None:
    """Extrait une archive ZIP en bloquant toute traversée de chemin (Zip Slip) et les liens symboliques."""
    target_resolved = target_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            unix_mode = (member.external_attr >> 16) & 0o170000
            if stat.S_ISLNK(unix_mode):
                raise HTTPException(
                    status_code=400,
                    detail=f"Lien symbolique interdit dans l'archive ZIP : {member.filename}",
                )
            dest_path = (target_resolved / member.filename).resolve()
            if not dest_path.is_relative_to(target_resolved):
                raise HTTPException(
                    status_code=400,
                    detail=f"Chemin dangereux détecté dans l'archive ZIP : {member.filename}",
                )
        zf.extractall(target_resolved)


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["Santé"],
    summary="Vérifier l'état du serveur backend",
)
def health_check() -> HealthResponse:
    """Retourne le statut de disponibilité du backend AutoDoc AI."""
    return HealthResponse(
        status="ok",
        app=os.getenv("APP_NAME", "AutoDoc AI"),
        version=os.getenv("APP_VERSION", "0.1.0"),
        environment=os.getenv("ENVIRONMENT", "development"),
    )


@router.post(
    "/api/projects/import",
    response_model=ImportProjectResponse,
    tags=["Projets"],
    summary="Importer un projet (dossier local, URL GitHub ou archive ZIP)",
)
async def import_project(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    local_path: Optional[str] = Form(default=None),
    github_url: Optional[str] = Form(default=None),
) -> ImportProjectResponse:
    """Importe un projet logiciel de manière sécurisée (JSON ou multipart/form-data) et retourne son `project_id`."""
    project_id = str(uuid.uuid4())[:8]
    effective_local = local_path
    effective_github = github_url

    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        try:
            raw_json = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Corps JSON invalide : {exc}") from exc
        if not isinstance(raw_json, dict):
            raise HTTPException(status_code=422, detail="Objet JSON attendu.")
        try:
            payload = ImportProjectRequest.model_validate(raw_json)
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        effective_local = effective_local or payload.local_path
        effective_github = effective_github or payload.github_url

    if file is not None:
        if not file.filename or not file.filename.lower().endswith(".zip"):
            raise HTTPException(status_code=400, detail="Seules les archives .zip sont acceptées.")
        dest_dir = IMPORTS_DIR / project_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        zip_tmp = dest_dir / "upload.zip"
        content = await file.read(MAX_ZIP_BYTES + 1)
        if len(content) > MAX_ZIP_BYTES:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="Archive ZIP trop volumineuse (> 50 Mo).")
        zip_tmp.write_bytes(content)
        try:
            _safe_extract_zip(zip_tmp, dest_dir)
        except HTTPException:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise
        except zipfile.BadZipFile as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail="Archive ZIP corrompue ou invalide.") from exc
        finally:
            zip_tmp.unlink(missing_ok=True)
        proj_name = Path(file.filename).stem or project_id
        record = service.register_project(project_id, dest_dir, "zip", project_name=proj_name)
        return ImportProjectResponse(**record)

    if effective_local:
        resolved = Path(effective_local).expanduser().resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise HTTPException(status_code=404, detail=f"Dossier local introuvable : {effective_local}")
        record = service.register_project(project_id, resolved, "local")
        return ImportProjectResponse(**record)

    if effective_github:
        cleaned_url = effective_github.strip()
        if not GITHUB_URL_RE.match(cleaned_url):
            raise HTTPException(
                status_code=400,
                detail="URL GitHub invalide (format https://github.com/owner/repo requis).",
            )
        dest_dir = IMPORTS_DIR / project_id
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", "--", cleaned_url, str(dest_dir)],
                check=True,
                capture_output=True,
                text=True,
                timeout=60,
            )
        except Exception as exc:
            shutil.rmtree(dest_dir, ignore_errors=True)
            raise HTTPException(status_code=400, detail=f"Échec du clonage GitHub : {exc}") from exc
        repo_name = cleaned_url.rstrip("/").removesuffix(".git").split("/")[-1] or project_id
        record = service.register_project(project_id, dest_dir, "github", project_name=repo_name)
        return ImportProjectResponse(**record)

    raise HTTPException(
        status_code=400,
        detail="Fournissez un fichier ZIP, un `local_path` ou une `github_url`.",
    )


@router.post(
    "/api/projects/analyze",
    response_model=AnalyzeProjectResponse,
    tags=["Projets"],
    summary="Lancer l'analyse complète d'un projet importé",
)
def analyze_project_endpoint(payload: AnalyzeProjectRequest) -> AnalyzeProjectResponse:
    """Exécute l'analyse AST, la détection d'endpoints, les écarts, les générateurs et le RAG."""
    try:
        result = service.analyze_project(
            payload.project_id,
            incremental=payload.incremental,
            git_base_ref=payload.git_base_ref,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AnalyzeProjectResponse(**result)


@router.get(
    "/api/projects/{project_id}",
    tags=["Projets"],
    summary="Obtenir les informations et statistiques d'un projet",
)
def get_project_info(project_id: str) -> dict[str, Any]:
    """Retourne les métadonnées et statistiques du projet."""
    if project_id not in service.projects:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {project_id}")
    proj = dict(service.projects[project_id])
    proj.pop("documentation_content", None)
    return proj


@router.get(
    "/api/projects/{project_id}/documentation",
    tags=["Projets"],
    summary="Récupérer la documentation générée",
)
def get_project_documentation(project_id: str) -> dict[str, Any]:
    """Retourne les contenus Markdown, README, OpenAPI et Mermaid générés."""
    if project_id not in service.projects:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {project_id}")
    proj = service.projects[project_id]
    if "documentation_content" not in proj:
        raise HTTPException(status_code=400, detail="Le projet n'a pas encore été analysé.")
    return {
        "project_id": project_id,
        "documentation": proj["documentation"],
        "content": proj["documentation_content"],
    }


@router.get(
    "/api/projects/{project_id}/discrepancies",
    tags=["Projets"],
    summary="Récupérer les écarts code/documentation détectés",
)
def get_project_discrepancies(project_id: str) -> dict[str, Any]:
    """Retourne la liste des écarts détectés entre le code et la documentation."""
    if project_id not in service.projects:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {project_id}")
    proj = service.projects[project_id]
    if "discrepancies" not in proj:
        raise HTTPException(status_code=400, detail="Le projet n'a pas encore été analysé.")
    return {
        "project_id": project_id,
        "total_discrepancies": len(proj["discrepancies"]),
        "discrepancies": proj["discrepancies"],
    }


@router.post(
    "/api/projects/{project_id}/ask",
    response_model=AskQuestionResponse,
    tags=["RAG"],
    summary="Poser une question sur le projet analysé via le système RAG",
)
def ask_project_question(project_id: str, payload: AskQuestionRequest) -> AskQuestionResponse:
    """Interroge l'index RAG du projet et retourne une réponse sourcée."""
    try:
        answer = service.ask_project(project_id, payload.question)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AskQuestionResponse(**answer)
