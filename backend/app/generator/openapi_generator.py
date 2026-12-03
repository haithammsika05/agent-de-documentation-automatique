"""Module 4.3 — Générateur et validateur OpenAPI 3.0.3 (JSON & YAML)."""

import json
from typing import Any

import yaml


def validate_openapi_spec(spec: dict[str, Any]) -> tuple[bool, list[str]]:
    """Valide la structure minimale OpenAPI 3.x de la spécification générée."""
    errors: list[str] = []
    if not str(spec.get("openapi", "")).startswith("3."):
        errors.append("La version 'openapi' doit commencer par '3.'.")
    if "info" not in spec or "title" not in spec["info"] or "version" not in spec["info"]:
        errors.append("La section 'info' doit contenir 'title' et 'version'.")
    if "paths" not in spec or not isinstance(spec["paths"], dict):
        errors.append("La section 'paths' est manquante ou invalide.")
    return len(errors) == 0, errors


def generate_openapi_spec(
    project_name: str,
    endpoints_result: dict[str, Any],
) -> dict[str, Any]:
    """Construit une spécification OpenAPI 3.0.3 à partir des endpoints détectés."""
    paths: dict[str, dict[str, Any]] = {}

    for ep in endpoints_result.get("endpoints", []):
        path = ep["path"]
        method = ep["method"].lower()
        parameters: list[dict[str, Any]] = []

        for p_param in ep.get("path_parameters", []):
            parameters.append(
                {
                    "name": p_param,
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                }
            )

        for q_param in ep.get("query_parameters", []):
            parameters.append(
                {
                    "name": q_param["name"],
                    "in": "query",
                    "required": False,
                    "schema": {"type": "string"},
                }
            )

        operation: dict[str, Any] = {
            "summary": ep.get("function_name", "endpoint"),
            "description": ep.get("docstring") if ep.get("docstring") != "unknown" else "",
            "responses": {
                "200": {
                    "description": f"Réponse ({ep.get('response_type', 'unknown')})"
                }
            },
        }
        if parameters:
            operation["parameters"] = parameters

        if ep.get("request_body") not in (None, "none", "unknown"):
            operation["requestBody"] = {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "title": ep["request_body"]}
                    }
                },
            }

        paths.setdefault(path, {})[method] = operation

    spec = {
        "openapi": "3.0.3",
        "info": {
            "title": f"{project_name} API",
            "version": "1.0.0",
            "description": "Spécification OpenAPI générée automatiquement par AutoDoc AI.",
        },
        "paths": paths,
    }

    is_valid, errors = validate_openapi_spec(spec)
    if not is_valid:
        raise ValueError(f"Spécification OpenAPI invalide : {errors}")

    return spec


def export_openapi_formats(spec: dict[str, Any]) -> tuple[str, str]:
    """Retourne la spécification au format (JSON, YAML)."""
    json_str = json.dumps(spec, indent=2, ensure_ascii=False)
    yaml_str = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)
    return json_str, yaml_str
