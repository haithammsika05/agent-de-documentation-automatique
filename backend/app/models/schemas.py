"""Schémas Pydantic pour la validation des requêtes et réponses de l'API AutoDoc AI."""

from typing import Any, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Réponse retournée par la route GET /health."""

    status: str
    app: str
    version: str
    environment: str


class ImportProjectRequest(BaseModel):
    """Requête JSON d'importation d'un projet (URL GitHub ou dossier local)."""

    local_path: Optional[str] = Field(default=None, description="Chemin local accessible par le backend")
    github_url: Optional[str] = Field(default=None, description="URL d'un dépôt GitHub public")


class ImportProjectResponse(BaseModel):
    """Réponse après importation d'un projet."""

    project_id: str
    project_name: str
    source_type: str
    status: str


class AnalyzeProjectRequest(BaseModel):
    """Requête pour lancer l'analyse d'un projet importé."""

    project_id: str
    incremental: bool = False
    git_base_ref: Optional[str] = None


class ProjectStatistics(BaseModel):
    """Statistiques d'analyse d'un projet."""

    files_analyzed: int
    functions: int
    classes: int
    endpoints: int


class DocumentationFiles(BaseModel):
    """Noms des fichiers de documentation générés."""

    readme: str
    modules: str
    openapi: str
    architecture: str


class AnalyzeProjectResponse(BaseModel):
    """Réponse complète d'analyse conforme au contrat d'intégration avec Zakaria."""

    project_id: str
    project_name: str
    status: str
    processing_time_sec: float
    statistics: ProjectStatistics
    documentation: DocumentationFiles
    discrepancies: list[dict[str, Any]] = Field(default_factory=list)
    incremental: Optional[dict[str, Any]] = None


class AskQuestionRequest(BaseModel):
    """Question posée au système RAG sur un projet analysé."""

    question: str = Field(..., min_length=2)


class AskQuestionResponse(BaseModel):
    """Réponse sourcée du système RAG."""

    answer: str
    sources: list[dict[str, Any]] = Field(default_factory=list)
