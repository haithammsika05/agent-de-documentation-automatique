"""Configuration centrale de l'application AutoDoc AI via Pydantic Settings."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_ollama_base_url(url: str) -> str:
    """Normalise une URL Ollama (supprime /api/generate ou /api/chat si présent)."""
    cleaned = (url or "http://localhost:11434").strip().rstrip("/")
    for suffix in ("/api/generate", "/api/chat", "/api/tags"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)]
    return cleaned.rstrip("/") or "http://localhost:11434"


class Settings(BaseSettings):
    """Paramètres de l'application chargés depuis les variables d'environnement."""

    app_name: str = "AutoDoc AI"
    app_version: str = "0.1.0"
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000
    allowed_origins: str = "http://localhost:8501,http://127.0.0.1:8501"

    # Configuration LLM local (Ollama par défaut)
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_url: str = ""
    llm_model: str = "qwen2.5-coder:7b"
    llm_timeout_sec: float = 30.0
    llm_temperature: float = 0.1

    # Option legacy compatible OpenAI (désactivée par défaut)
    openai_api_url: str = "https://api.openai.com/v1/chat/completions"
    llm_api_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def effective_ollama_base_url(self) -> str:
        """Retourne l'URL de base Ollama en priorisant `OLLAMA_BASE_URL` ou `OLLAMA_URL`."""
        raw = self.ollama_url.strip() or self.ollama_base_url
        return normalize_ollama_base_url(raw)


@lru_cache
def get_settings() -> Settings:
    """Retourne l'instance unique de configuration."""
    return Settings()
