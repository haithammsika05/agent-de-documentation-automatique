"""Module 5 — Agent intelligent LLM configurable (Ollama / API compatible OpenAI / mode déterministe sans LLM)."""

import os
from typing import Any

import httpx
from pydantic import BaseModel, Field


class ModuleDescription(BaseModel):
    """Réponse structurée et validée pour la description d'un module."""

    module_name: str
    summary: str
    source_file: str
    verified_elements: list[str] = Field(default_factory=list)


class LLMAgent:
    """Agent LLM s'appuyant strictement sur les faits extraits par l'analyse AST."""

    def __init__(self) -> None:
        self.provider = os.getenv("LLM_PROVIDER", "none").lower()
        self.ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
        self.openai_url = os.getenv("OPENAI_API_URL", "https://api.openai.com/v1/chat/completions")
        self.model_name = os.getenv("LLM_MODEL", "qwen2.5-coder:7b")
        self.api_key = os.getenv("LLM_API_KEY", "")

    def is_llm_enabled(self) -> bool:
        """Indique si un fournisseur LLM actif est configuré."""
        return self.provider in {"ollama", "openai"}

    def describe_module(self, module_info: dict[str, Any]) -> ModuleDescription:
        """Génère une description vérifiable d'un module à partir de son analyse AST."""
        file_path = module_info.get("file_path", "unknown")
        module_name = module_info.get("module_name", "unknown")
        functions = [f["name"] for f in module_info.get("functions", [])]
        classes = [c["name"] for c in module_info.get("classes", [])]
        verified = functions + classes

        docstring = module_info.get("module_docstring")
        fallback_summary = (
            docstring
            if docstring
            else (
                f"Module `{module_name}` ({file_path}) contenant "
                f"{len(classes)} classe(s) et {len(functions)} fonction(s)."
            )
        )

        prompt = (
            "Tu es un assistant technique. Résume en 2 phrases en français le rôle du module "
            f"`{file_path}` uniquement à partir des éléments suivants (n'invente rien) : "
            f"docstring={docstring}, classes={classes}, fonctions={functions}."
        )

        if self.provider == "ollama":
            try:
                response = httpx.post(
                    self.ollama_url,
                    json={
                        "model": self.model_name,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"temperature": 0.2},
                    },
                    timeout=30.0,
                )
                response.raise_for_status()
                text = response.json().get("response", "").strip()
                if text:
                    fallback_summary = text
            except Exception:
                pass
        elif self.provider == "openai" and self.api_key:
            try:
                response = httpx.post(
                    self.openai_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model_name,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    },
                    timeout=30.0,
                )
                response.raise_for_status()
                choices = response.json().get("choices", [])
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    if text:
                        fallback_summary = text
            except Exception:
                pass

        return ModuleDescription(
            module_name=module_name,
            summary=fallback_summary,
            source_file=file_path,
            verified_elements=verified,
        )
