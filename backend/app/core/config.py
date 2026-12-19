"""Central configuration for DocuMind AI (environment variables / .env)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings. Every value can be overridden with an env var of the same name."""

    app_name: str = "DocuAgent AI"
    app_version: str = "1.0.0"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    data_dir: Path = BACKEND_DIR / "data"
    database_url: str = ""

    max_upload_mb: int = 50
    max_files_per_project: int = 5000
    max_file_kb: int = 512

    # Documentation is written by models trained in this project, run locally (no Ollama, no external API):
    # docgen = Transformer trained from scratch (default), finetuned = Qwen2.5-Coder-0.5B + our LoRA adapter,
    # local_base = the same Qwen model without the adapter (comparison), static = analysis only.
    generation_mode: str = "docgen"  # static | local_base | finetuned | docgen

    training_dir: Path = ROOT_DIR / "training"
    training_config: Path = ROOT_DIR / "training" / "config.yaml"  # dataset + fine-tuning configuration
    models_dir: Path = ROOT_DIR / "models"
    reports_dir: Path = ROOT_DIR / "reports"

    model_config = SettingsConfigDict(env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"), extra="ignore")

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'docuagent.db').as_posix()}"

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def output_dir(self) -> Path:
        return self.data_dir / "outputs"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    return settings
