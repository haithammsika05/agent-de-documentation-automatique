"""OllamaService: talks to a local Ollama server through its REST API.

Ollama only *runs* models. Training happens in ``training/`` (Unsloth / PEFT); a fine-tuned
adapter becomes usable here only after it was exported to GGUF and registered with ``ollama create``.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings


class OllamaError(RuntimeError):
    code = "ollama_error"


class OllamaUnavailable(OllamaError):
    code = "ollama_unavailable"


class OllamaTimeout(OllamaError):
    code = "ollama_timeout"


class OllamaModelNotFound(OllamaError):
    code = "model_not_found"


class InvalidLLMOutput(OllamaError):
    code = "invalid_output"


@dataclass
class GenerationResult:
    model: str
    text: str
    duration_ms: float
    eval_count: int | None = None
    tokens_per_sec: float | None = None
    parsed: Any = None


def extract_json(text: str) -> Any:
    """Parse JSON from a model answer (tolerates ```json fences and leading prose)."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = min([i for i in (cleaned.find("{"), cleaned.find("[")) if i >= 0], default=-1)
        if start < 0:
            raise InvalidLLMOutput("The model answer does not contain JSON.")
        end = max(cleaned.rfind("}"), cleaned.rfind("]"))
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise InvalidLLMOutput(f"Invalid JSON returned by the model: {exc}") from exc


class OllamaService:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        s = get_settings()
        self.base_url = (base_url or s.ollama_base_url).rstrip("/")
        self.timeout = timeout or s.ollama_timeout_sec

    # ---------------------------------------------------------------- discovery
    @staticmethod
    def cli_installed() -> dict[str, Any]:
        path = shutil.which("ollama")
        info: dict[str, Any] = {"installed": bool(path), "path": path, "version": None}
        if path:
            try:
                out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=5)
                m = re.search(r"(\d+\.\d+\.\d+)", out.stdout + out.stderr)
                info["version"] = m.group(1) if m else None
            except (OSError, subprocess.SubprocessError):
                pass
        return info

    def status(self) -> dict[str, Any]:
        cli = self.cli_installed()
        started = time.perf_counter()
        try:
            r = httpx.get(f"{self.base_url}/api/version", timeout=3.0)
            r.raise_for_status()
            return {"reachable": True, "url": self.base_url, "server_version": r.json().get("version"),
                    "latency_ms": round((time.perf_counter() - started) * 1000, 1), "cli": cli}
        except httpx.HTTPError as exc:
            return {"reachable": False, "url": self.base_url, "error": str(exc) or exc.__class__.__name__, "cli": cli}

    def list_models(self) -> list[dict[str, Any]]:
        try:
            r = httpx.get(f"{self.base_url}/api/tags", timeout=5.0)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            raise OllamaUnavailable(f"Ollama server not reachable at {self.base_url}: {exc}") from exc
        models = []
        for m in r.json().get("models", []):
            d = m.get("details", {}) or {}
            models.append({"name": m.get("name"), "size_bytes": m.get("size"), "modified_at": m.get("modified_at"),
                           "family": d.get("family"), "parameter_size": d.get("parameter_size"),
                           "quantization": d.get("quantization_level"), "format": d.get("format")})
        return models

    def has_model(self, name: str) -> bool:
        names = {m["name"] for m in self.list_models()}
        return name in names or f"{name}:latest" in names

    # ---------------------------------------------------------------- generation
    def generate(self, model: str, prompt: str, system: str | None = None, json_mode: bool = False,
                 temperature: float = 0.1, num_predict: int = 1024, timeout: float | None = None) -> GenerationResult:
        payload: dict[str, Any] = {"model": model, "prompt": prompt, "stream": False,
                                   "options": {"temperature": temperature, "num_predict": num_predict}}
        if system:
            payload["system"] = system
        if json_mode:
            payload["format"] = "json"
        started = time.perf_counter()
        try:
            r = httpx.post(f"{self.base_url}/api/generate", json=payload,
                           timeout=httpx.Timeout(timeout or self.timeout, connect=3.0))
        except httpx.ConnectError as exc:
            raise OllamaUnavailable(f"Ollama server not reachable at {self.base_url}.") from exc
        except httpx.TimeoutException as exc:
            raise OllamaTimeout(f"Model '{model}' did not answer within {timeout or self.timeout:.0f}s.") from exc
        if r.status_code == 404:
            raise OllamaModelNotFound(f"Model '{model}' is not installed. Run: ollama pull {model}")
        if r.status_code >= 400:
            raise OllamaError(f"Ollama error {r.status_code}: {r.text[:300]}")
        data = r.json()
        duration = (time.perf_counter() - started) * 1000
        eval_count = data.get("eval_count")
        eval_ns = data.get("eval_duration") or 0
        tps = round(eval_count / (eval_ns / 1e9), 2) if eval_count and eval_ns else None
        return GenerationResult(model=model, text=(data.get("response") or "").strip(), duration_ms=round(duration, 1),
                                eval_count=eval_count, tokens_per_sec=tps)

    def generate_json(self, model: str, prompt: str, system: str | None = None, required_keys: list[str] | None = None,
                      retries: int = 1, **kwargs: Any) -> GenerationResult:
        """Generate, parse and validate a JSON object; retry once with a correction message."""
        last_error: Exception | None = None
        current = prompt
        for _ in range(retries + 1):
            res = self.generate(model, current, system=system, json_mode=True, **kwargs)
            try:
                parsed = extract_json(res.text)
                if not isinstance(parsed, dict):
                    raise InvalidLLMOutput("Expected a JSON object.")
                missing = [k for k in (required_keys or []) if k not in parsed]
                if missing:
                    raise InvalidLLMOutput(f"Missing keys in JSON answer: {missing}")
                res.parsed = parsed
                return res
            except InvalidLLMOutput as exc:
                last_error = exc
                current = f"{prompt}\n\nYour previous answer was invalid ({exc}). Answer with ONE valid JSON object only."
        raise InvalidLLMOutput(str(last_error))
