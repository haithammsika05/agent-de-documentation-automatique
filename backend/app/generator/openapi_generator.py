"""Module 4.3 — Générateur et validateur strict OpenAPI 3.0.3 (JSON & YAML) avec boucle de retry LLM."""

from __future__ import annotations

import copy
import json
import re
from typing import TYPE_CHECKING, Any

import yaml

try:
    from openapi_spec_validator import validate as openapi_validate
except ImportError:  # pragma: no cover
    openapi_validate = None

if TYPE_CHECKING:
    from app.generator.llm_agent import LLMAgent

VALID_HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head", "trace"}
FLASK_PARAM_RE = re.compile(r"<(?:\w+:)?(\w+)>")
EXPRESS_PARAM_RE = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")


def to_openapi_path(raw_path: str) -> str:
    """Normalise un chemin FastAPI, Flask (<id>) ou Express (:id) au format OpenAPI ({id})."""
    path = raw_path if raw_path.startswith("/") else f"/{raw_path}"
    path = FLASK_PARAM_RE.sub(r"{\1}", path)
    path = EXPRESS_PARAM_RE.sub(r"{\1}", path)
    return path


def python_type_to_openapi_schema(
    type_str: str | None,
    schemas: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convertit une annotation de type Python/TS en schéma OpenAPI 3 valide."""
    if not type_str or type_str == "unknown":
        return {"type": "string"}

    cleaned = type_str.strip()
    if schemas and cleaned in schemas:
        return {"$ref": f"#/components/schemas/{cleaned}"}

    lower = cleaned.lower()
    if lower in {"int", "integer"}:
        return {"type": "integer"}
    if lower in {"float", "number", "decimal"}:
        return {"type": "number"}
    if lower in {"bool", "boolean"}:
        return {"type": "boolean"}
    if lower.startswith(("list", "sequence", "set", "tuple")) or lower.endswith("[]"):
        return {"type": "array", "items": {"type": "string"}}
    if lower.startswith(("dict", "mapping", "object", "record")):
        return {"type": "object"}
    if lower.startswith(("optional[", "union[")):
        inner = cleaned[cleaned.find("[") + 1 : -1].split(",")[0].strip()
        return python_type_to_openapi_schema(inner, schemas=schemas)
    return {"type": "string"}


def validate_openapi_spec(spec: dict[str, Any]) -> tuple[bool, list[str]]:
    """Valide structurellement et sémantiquement la spécification OpenAPI 3.x."""
    errors: list[str] = []
    if not isinstance(spec, dict):
        return False, ["La spécification doit être un objet JSON/dict."]

    if not str(spec.get("openapi", "")).startswith("3."):
        errors.append("La version 'openapi' doit commencer par '3.'.")

    info = spec.get("info")
    if not isinstance(info, dict) or not info.get("title") or not info.get("version"):
        errors.append("La section 'info' doit contenir 'title' et 'version'.")

    paths = spec.get("paths")
    if not isinstance(paths, dict):
        errors.append("La section 'paths' est manquante ou invalide.")
    else:
        for path_key, path_item in paths.items():
            if not str(path_key).startswith("/"):
                errors.append(f"Le chemin '{path_key}' doit commencer par '/'.")
            if not isinstance(path_item, dict):
                errors.append(f"L'entrée paths['{path_key}'] doit être un objet.")
                continue
            for method_key, op in path_item.items():
                if method_key.lower() not in VALID_HTTP_METHODS:
                    continue
                if not isinstance(op, dict) or not isinstance(op.get("responses"), dict) or not op["responses"]:
                    errors.append(f"L'opération {method_key.upper()} {path_key} doit définir 'responses'.")

    if errors:
        return False, errors

    if openapi_validate is not None:
        try:
            openapi_validate(spec)
        except Exception as exc:
            return False, [str(exc)]

    return True, []


def _build_components_schemas(raw_schemas: dict[str, dict[str, Any]]) -> dict[str, Any]:
    components: dict[str, Any] = {}
    for model_name, model_info in raw_schemas.items():
        properties: dict[str, Any] = {}
        required: list[str] = []
        for field in model_info.get("fields", []):
            fname = field["name"]
            properties[fname] = python_type_to_openapi_schema(field.get("type"))
            if field.get("required"):
                required.append(fname)
        schema_obj: dict[str, Any] = {"type": "object", "properties": properties}
        if required:
            schema_obj["required"] = required
        components[model_name] = schema_obj
    return components


def _build_base_openapi_spec(project_name: str, endpoints_result: dict[str, Any]) -> dict[str, Any]:
    raw_schemas = endpoints_result.get("schemas", {})
    components_schemas = _build_components_schemas(raw_schemas)
    paths: dict[str, dict[str, Any]] = {}

    for ep in endpoints_result.get("endpoints", []):
        path = to_openapi_path(ep["path"])
        method = ep["method"].lower()
        if method not in VALID_HTTP_METHODS:
            continue

        seen_params: set[tuple[str, str]] = set()
        parameters: list[dict[str, Any]] = []

        # Associer les types éventuellement connus aux paramètres de chemin
        path_param_types = dict(ep.get("path_parameter_types", {}))

        for p_param in ep.get("path_parameters", []):
            key = (p_param, "path")
            if key in seen_params:
                continue
            seen_params.add(key)
            parameters.append(
                {
                    "name": p_param,
                    "in": "path",
                    "required": True,
                    "schema": python_type_to_openapi_schema(path_param_types.get(p_param)),
                }
            )

        for q_param in ep.get("query_parameters", []):
            q_name = q_param.get("name")
            if not q_name:
                continue
            key = (q_name, "query")
            if key in seen_params:
                continue
            seen_params.add(key)
            parameters.append(
                {
                    "name": q_name,
                    "in": "query",
                    "required": False,
                    "schema": python_type_to_openapi_schema(q_param.get("type")),
                }
            )

        status_code = str(ep.get("status_code") or 200)
        resp_type = ep.get("response_type", "unknown")
        resp_obj: dict[str, Any] = {"description": f"Réponse ({resp_type})"}
        if resp_type not in {"unknown", "none", "None"}:
            resp_obj["content"] = {
                "application/json": {
                    "schema": python_type_to_openapi_schema(resp_type, schemas=components_schemas)
                }
            }

        responses: dict[str, Any] = {status_code: resp_obj}
        if parameters or ep.get("request_body") not in (None, "none", "unknown"):
            responses["422"] = {"description": "Erreur de validation des paramètres"}

        docstring = ep.get("docstring")
        operation: dict[str, Any] = {
            "summary": ep.get("function_name", "endpoint"),
            "description": docstring if docstring and docstring != "unknown" else f"Endpoint `{ep.get('file_path', '')}:{ep.get('line', 1)}`",
            "responses": responses,
        }
        if parameters:
            operation["parameters"] = parameters

        req_body = ep.get("request_body")
        if req_body not in (None, "none", "unknown"):
            if req_body in components_schemas:
                body_schema: dict[str, Any] = {"$ref": f"#/components/schemas/{req_body}"}
            else:
                body_schema = {"type": "object", "title": str(req_body)}
            operation["requestBody"] = {
                "required": True,
                "content": {"application/json": {"schema": body_schema}},
            }

        paths.setdefault(path, {})[method] = operation

    spec: dict[str, Any] = {
        "openapi": "3.0.3",
        "info": {
            "title": f"{project_name} API",
            "version": "1.0.0",
            "description": "Spécification OpenAPI générée automatiquement par AutoDoc AI.",
        },
        "paths": paths,
    }
    if components_schemas:
        spec["components"] = {"schemas": components_schemas}
    return spec


def generate_openapi_spec(
    project_name: str,
    endpoints_result: dict[str, Any],
    agent: "LLMAgent | None" = None,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Construit et valide une spécification OpenAPI 3.0.3 (avec enrichissement LLM et retry si invalide)."""
    base_spec = _build_base_openapi_spec(project_name, endpoints_result)
    is_valid, errors = validate_openapi_spec(base_spec)
    if not is_valid:
        raise ValueError(f"Spécification OpenAPI invalide : {errors}")

    if agent is None or not agent.is_llm_enabled() or not base_spec["paths"]:
        return base_spec

    endpoints_summary = [
        {
            "method": ep["method"],
            "path": to_openapi_path(ep["path"]),
            "function": ep["function_name"],
            "file": ep["file_path"],
            "line": ep["line"],
            "docstring": ep.get("docstring"),
        }
        for ep in endpoints_result.get("endpoints", [])
    ]
    base_prompt = (
        "Enrichis uniquement les champs 'summary', 'description' et 'tags' des opérations de cette "
        "spécification OpenAPI 3.0.3 au format JSON. Interdiction d'ajouter ou modifier des routes, "
        "méthodes HTTP ou paramètres.\n"
        f"Endpoints vérifiés:\n{json.dumps(endpoints_summary, ensure_ascii=False)}\n"
        f"Spec OpenAPI initiale:\n{json.dumps(base_spec, ensure_ascii=False)}"
    )

    last_errors: list[str] = []
    for attempt in range(max_retries + 1):
        prompt = base_prompt
        if attempt > 0 and last_errors:
            prompt = (
                f"{base_prompt}\n\nCORRECTION OBLIGATOIRE (tentative {attempt + 1}) : "
                f"La spécification précédente était invalide ({'; '.join(last_errors[:4])}). "
                "Corrige le JSON pour qu'il soit strictement valide OpenAPI 3.0.3."
            )
        raw_reply = agent.generate_text(prompt, json_mode=True)
        if not raw_reply:
            break
        try:
            candidate = json.loads(raw_reply)
        except Exception as exc:
            last_errors = [f"JSON invalide: {exc}"]
            continue

        if not isinstance(candidate, dict):
            last_errors = ["La réponse JSON doit être un objet OpenAPI."]
            continue

        # Garde-fou anti-hallucination : mêmes routes/méthodes que l'AST
        candidate_paths = candidate.get("paths")
        if not isinstance(candidate_paths, dict) or set(candidate_paths.keys()) != set(base_spec["paths"].keys()):
            last_errors = ["Les chemins 'paths' ne correspondent pas aux routes extraites par l'AST."]
            continue

        merged = copy.deepcopy(base_spec)
        mismatch = False
        for p_key, ops in base_spec["paths"].items():
            cand_ops = candidate_paths.get(p_key, {})
            if not isinstance(cand_ops, dict) or set(cand_ops.keys()) != set(ops.keys()):
                last_errors = [f"Méthodes HTTP modifiées pour {p_key}."]
                mismatch = True
                break
            for m_key in ops:
                c_op = cand_ops[m_key]
                if isinstance(c_op, dict):
                    if isinstance(c_op.get("summary"), str) and c_op["summary"].strip():
                        merged["paths"][p_key][m_key]["summary"] = c_op["summary"].strip()
                    if isinstance(c_op.get("description"), str) and c_op["description"].strip():
                        merged["paths"][p_key][m_key]["description"] = c_op["description"].strip()
                    if isinstance(c_op.get("tags"), list) and all(isinstance(t, str) for t in c_op["tags"]):
                        merged["paths"][p_key][m_key]["tags"] = c_op["tags"]
        if mismatch:
            continue

        ok, val_errors = validate_openapi_spec(merged)
        if ok:
            return merged
        last_errors = val_errors

    return base_spec


def export_openapi_formats(spec: dict[str, Any]) -> tuple[str, str]:
    """Retourne la spécification au format (JSON, YAML)."""
    json_str = json.dumps(spec, indent=2, ensure_ascii=False)
    yaml_str = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)
    return json_str, yaml_str
