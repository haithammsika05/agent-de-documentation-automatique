"""Module 5 — Agent intelligent LLM configurable (Ollama par défaut / compatible OpenAI / fallback déterministe)."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.core.config import Settings, normalize_ollama_base_url
from app.generator.grounding import (
    GroundingInventory,
    build_module_inventory,
    verify_text_grounding,
)

logger = logging.getLogger(__name__)

ANTI_HALLUCINATION_SYSTEM_PROMPT = (
    "Tu es un assistant d'ingénierie logicielle strictement factuel. "
    "Tu dois documenter UNIQUEMENT les éléments présents dans l'analyse statique fournie. "
    "N'invente jamais de fonctions, classes, paramètres, fichiers, endpoints ou numéros de ligne. "
    "Cite tes sources au format [chemin/fichier:ligne]."
)


class ModuleDescription(BaseModel):
    """Réponse structurée et validée pour la description d'un module."""

    module_name: str
    summary: str
    source_file: str
    verified_elements: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    grounding_score: float = 1.0


class LLMAgent:
    """Agent LLM local (Ollama par défaut) s'appuyant strictement sur les faits extraits par l'AST."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or Settings()
        self.provider = (cfg.llm_provider or "ollama").strip().lower()
        self.ollama_base_url = cfg.effective_ollama_base_url
        self.ollama_url = f"{self.ollama_base_url}/api/generate"
        self.openai_url = cfg.openai_api_url
        self.model_name = cfg.llm_model
        self.api_key = cfg.llm_api_key
        self.timeout_sec = float(cfg.llm_timeout_sec)
        self.temperature = float(cfg.llm_temperature)
        self._ollama_unreachable = False

    def is_llm_enabled(self) -> bool:
        """Indique si un fournisseur LLM actif est configuré."""
        if self.provider == "ollama":
            return True
        if self.provider == "openai":
            return bool(self.api_key)
        return False

    def check_ollama_health(self, timeout_sec: float = 1.5) -> dict[str, Any]:
        """Vérifie si le serveur Ollama local répond et retourne les modèles disponibles."""
        tags_url = f"{self.ollama_base_url}/api/tags"
        try:
            resp = httpx.get(tags_url, timeout=timeout_sec)
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            self._ollama_unreachable = False
            return {"available": True, "url": self.ollama_base_url, "models": models}
        except Exception as exc:
            return {"available": False, "url": self.ollama_base_url, "models": [], "error": str(exc)}

    def set_ollama_url(self, url: str) -> None:
        """Met à jour dynamiquement l'URL du serveur Ollama."""
        self.ollama_base_url = normalize_ollama_base_url(url)
        self.ollama_url = f"{self.ollama_base_url}/api/generate"
        self._ollama_unreachable = False

    def generate_text(
        self,
        prompt: str,
        system: str | None = ANTI_HALLUCINATION_SYSTEM_PROMPT,
        json_mode: bool = False,
        temperature: float | None = None,
    ) -> str | None:
        """Appelle le fournisseur LLM configuré et retourne le texte brut, ou None si indisponible."""
        if not self.is_llm_enabled():
            return None

        temp = self.temperature if temperature is None else temperature
        full_prompt = f"{system}\n\n{prompt}" if system else prompt

        if self.provider == "ollama":
            if self._ollama_unreachable:
                return None
            payload: dict[str, Any] = {
                "model": self.model_name,
                "prompt": full_prompt,
                "stream": False,
                "options": {"temperature": temp},
            }
            if json_mode:
                payload["format"] = "json"
            try:
                response = httpx.post(
                    self.ollama_url,
                    json=payload,
                    timeout=httpx.Timeout(self.timeout_sec, connect=0.5),
                )
                response.raise_for_status()
                text = response.json().get("response", "").strip()
                return text or None
            except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                self._ollama_unreachable = True
                logger.warning("Serveur Ollama inaccessible sur %s : %s", self.ollama_url, exc)
                return None
            except Exception as exc:
                logger.warning("Échec appel Ollama (%s) : %s", self.model_name, exc)
                return None

        if self.provider == "openai" and self.api_key:
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            body: dict[str, Any] = {
                "model": self.model_name,
                "messages": messages,
                "temperature": temp,
            }
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            try:
                response = httpx.post(
                    self.openai_url,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=body,
                    timeout=httpx.Timeout(self.timeout_sec, connect=2.0),
                )
                response.raise_for_status()
                choices = response.json().get("choices", [])
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    return text or None
            except Exception as exc:
                logger.warning("Échec appel OpenAI-compatible : %s", exc)
                return None

        return None

    def generate_grounded_text(
        self,
        prompt: str,
        inventory: GroundingInventory,
        fallback: str,
        system: str | None = ANTI_HALLUCINATION_SYSTEM_PROMPT,
        max_retries: int = 1,
    ) -> tuple[str, float, list[str]]:
        """Génère un texte via LLM puis vérifie qu'aucun symbole/fichier n'est halluciné."""
        if not self.is_llm_enabled():
            return fallback, 1.0, []

        current_prompt = prompt
        for attempt in range(max_retries + 1):
            candidate = self.generate_text(current_prompt, system=system)
            if not candidate:
                break
            report = verify_text_grounding(candidate, inventory)
            if report.is_grounded:
                return candidate, report.score, report.valid_citations
            if attempt < max_retries:
                problems = report.unknown_identifiers + report.invalid_citations
                current_prompt = (
                    f"{prompt}\n\n"
                    "CORRECTION OBLIGATOIRE : Ta réponse précédente mentionnait des éléments "
                    f"absents de l'analyse statique ({', '.join(problems[:8])}). "
                    "Réécris la réponse en utilisant UNIQUEMENT les symboles et fichiers fournis."
                )

        return fallback, 1.0, []

    def describe_module(self, module_info: dict[str, Any]) -> ModuleDescription:
        """Génère une description vérifiable et sourcée d'un module à partir de son analyse AST."""
        file_path = module_info.get("file_path", "unknown")
        module_name = module_info.get("module_name", "unknown")
        lines_count = max(1, int(module_info.get("lines") or 1))
        functions = module_info.get("functions", [])
        classes = module_info.get("classes", [])
        func_names = [f["name"] for f in functions]
        cls_names = [c["name"] for c in classes]
        verified = func_names + cls_names
        default_citation = f"[{file_path}:1-{lines_count}]"

        docstring = module_info.get("module_docstring")
        fallback_summary = (
            docstring
            if docstring
            else (
                f"Module `{module_name}` (`{file_path}`, lignes 1–{lines_count}) contenant "
                f"{len(cls_names)} classe(s) et {len(func_names)} fonction(s)."
            )
        )

        if not self.is_llm_enabled():
            return ModuleDescription(
                module_name=module_name,
                summary=fallback_summary,
                source_file=file_path,
                verified_elements=verified,
                citations=[default_citation],
                grounding_score=1.0,
            )

        func_facts = [
            f"- {f.get('signature', f['name'])} [ligne {f.get('start_line', 1)}-{f.get('end_line', 1)}]"
            for f in functions[:12]
        ]
        cls_facts = [
            f"- class {c['name']} [ligne {c.get('start_line', 1)}-{c.get('end_line', 1)}]"
            for c in classes[:12]
        ]
        comments = [c.get("text", "") for c in module_info.get("comments", [])[:8]]

        prompt = (
            f"Résume en 2 phrases factuelles en français le rôle du module `{file_path}` "
            f"(lignes 1 à {lines_count}) en citant `{default_citation}` ou les lignes exactes.\n"
            f"Docstring module: {docstring or 'Aucune'}\n"
            f"Classes:\n" + ("\n".join(cls_facts) or "Aucune") + "\n"
            f"Fonctions:\n" + ("\n".join(func_facts) or "Aucune") + "\n"
            f"Commentaires: {comments or 'Aucun'}"
        )

        inventory = build_module_inventory(module_info)
        summary, score, valid_cits = self.generate_grounded_text(
            prompt=prompt,
            inventory=inventory,
            fallback=fallback_summary,
        )
        citations = valid_cits or [default_citation]

        return ModuleDescription(
            module_name=module_name,
            summary=summary,
            source_file=file_path,
            verified_elements=verified,
            citations=citations,
            grounding_score=score,
        )
