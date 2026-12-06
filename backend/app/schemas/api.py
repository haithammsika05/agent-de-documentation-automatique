"""Pydantic request/response models of the REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    source_type: str
    status: str
    created_at: datetime
    updated_at: datetime
    file_count: int
    languages: dict[str, int] = {}
    watching: bool = False
    summary: dict[str, Any] | None = None
    drift_score: float | None = None
    drift_issues: int | None = None


class GenerateRequest(BaseModel):
    mode: Literal["static", "ollama", "finetuned"] | None = None
    model: str | None = None
    max_llm_items: int | None = Field(default=None, ge=0, le=500)


class KindsRequest(BaseModel):
    kinds: list[str] = Field(min_length=1)


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    filename: str
    mode: str
    model: str | None
    valid: bool
    validation_errors: list[str]
    created_at: datetime
    size: int = 0


class LLMSelectRequest(BaseModel):
    ollama_model: str | None = None
    ollama_finetuned_model: str | None = None
    generation_mode: Literal["static", "ollama", "finetuned"] | None = None
    ollama_base_url: str | None = None


class LLMTestRequest(BaseModel):
    model: str
    task: Literal["function", "free"] = "function"
    language: Literal["python", "javascript", "typescript", "java"] = "python"
    code: str = Field(min_length=1, max_length=20000)
    prompt: str | None = Field(default=None, max_length=4000)
    temperature: float = Field(default=0.1, ge=0, le=2)


class SettingsUpdate(BaseModel):
    ollama_base_url: str | None = None
    ollama_model: str | None = None
    ollama_finetuned_model: str | None = None
    generation_mode: Literal["static", "ollama", "finetuned"] | None = None
    ollama_timeout_sec: float | None = Field(default=None, gt=0, le=3600)
    max_llm_items: int | None = Field(default=None, ge=0, le=500)


class PipelineRequest(BaseModel):
    skip_generate: bool = False


class TrainingStartRequest(BaseModel):
    dry_run: bool = True


class EvaluationRequest(BaseModel):
    modes: list[Literal["static", "ollama_base", "finetuned"]] = ["static", "ollama_base", "finetuned"]
    limit: int | None = Field(default=None, ge=1, le=10000)


class HumanRating(BaseModel):
    id: str
    mode: str
    accuracy: int = Field(ge=1, le=5)
    completeness: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    no_hallucination: int = Field(ge=1, le=5)
    comment: str | None = None
