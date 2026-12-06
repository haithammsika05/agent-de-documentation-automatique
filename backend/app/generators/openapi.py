"""OpenAPIGenerator: OpenAPI 3.0.3 (JSON + YAML) built only from statically detected endpoints."""

from __future__ import annotations

import json
import re
from typing import Any

import yaml

TYPE_MAP = {
    "int": "integer", "integer": "integer", "long": "integer", "Long": "integer", "Integer": "integer", "short": "integer",
    "float": "number", "double": "number", "Double": "number", "Float": "number", "number": "number", "Decimal": "number",
    "BigDecimal": "number", "str": "string", "string": "string", "String": "string", "UUID": "string",
    "bool": "boolean", "boolean": "boolean", "Boolean": "boolean", "date": "string", "datetime": "string",
    "dict": "object", "object": "object", "list": "array", "List": "array",
}


def schema_for(type_name: str | None, components: set[str]) -> dict[str, Any]:
    if not type_name or type_name == "unknown":
        return {}
    t = type_name.strip()
    t = re.sub(r"^Optional\[(.*)\]$", r"\1", t)
    t = re.sub(r"\s*\|\s*None$", "", t)
    m = re.match(r"^(?:list|List|Sequence|Iterable|Set|set|array)\[(.*)\]$", t) or re.match(r"^(?:List|Set|Collection)<(.*)>$", t) or re.match(r"^(.*)\[\]$", t)
    if m:
        return {"type": "array", "items": schema_for(m.group(1), components)}
    m = re.match(r"^(?:ResponseEntity|Optional|Mono)<(.*)>$", t)
    if m:
        return schema_for(m.group(1), components)
    if t in TYPE_MAP:
        out: dict[str, Any] = {"type": TYPE_MAP[t]}
        if t in {"datetime"}:
            out["format"] = "date-time"
        if t == "date":
            out["format"] = "date"
        return out
    if t in components:
        return {"$ref": f"#/components/schemas/{t}"}
    return {}


def _component_from_class(cls: dict, components: set[str]) -> dict[str, Any]:
    props: dict[str, Any] = {}
    required: list[str] = []
    for a in cls.get("attributes", []):
        name = a["name"]
        if name.isupper() or name.startswith("_") or name == "model_config":
            continue
        props[name] = schema_for(a.get("type"), components) or {}
        optional = (a.get("type") or "").startswith("Optional") or "None" in (a.get("type") or "") or a.get("default") is not None
        if not optional and cls.get("kind") != "interface":
            required.append(name)
        if cls.get("kind") == "interface" and a.get("default") is None:
            required.append(name)
    schema: dict[str, Any] = {"type": "object", "properties": props}
    if required:
        schema["required"] = required
    return schema


def collect_schema_classes(modules: list[dict], names: set[str]) -> dict[str, dict]:
    """Find class/record/interface definitions referenced by endpoints (body / response models)."""
    found: dict[str, dict] = {}
    index = {c["name"]: c for m in modules for c in m.get("classes", [])}
    queue = list(names)
    while queue:
        n = queue.pop()
        if n in found or n not in index:
            continue
        cls = index[n]
        attrs = list(cls.get("attributes", []))
        for b in cls.get("bases", []):  # inherit pydantic fields from parent models
            if b in index:
                attrs = list(index[b].get("attributes", [])) + attrs
                queue.append(b)
        found[n] = {**cls, "attributes": attrs}
        for a in attrs:
            for token in re.findall(r"[A-Z]\w+", a.get("type") or ""):
                if token in index:
                    queue.append(token)
    return found


def _type_tokens(t: str | None) -> set[str]:
    return set(re.findall(r"[A-Z]\w+", t or ""))


def build_openapi(project_name: str, endpoints: list[dict], modules: list[dict], version: str = "1.0.0") -> tuple[dict, list[str]]:
    warnings: list[str] = []
    referenced: set[str] = set()
    for ep in endpoints:
        referenced |= _type_tokens(ep.get("body"))
        for r in ep.get("responses", []):
            referenced |= _type_tokens(r.get("schema"))
    classes = collect_schema_classes(modules, referenced)
    comp_names = set(classes)
    components = {n: _component_from_class(c, comp_names) for n, c in sorted(classes.items())}
    paths: dict[str, dict] = {}
    op_ids: set[str] = set()
    for ep in endpoints:
        method = ep["method"].lower()
        if method not in {"get", "post", "put", "patch", "delete", "head", "options"}:
            warnings.append(f"{ep['method']} {ep['path']} ({ep['file']}): HTTP method not determinable statically, excluded from OpenAPI.")
            continue
        path = re.sub(r"{(\w+):[^}]*}", r"{\1}", ep["path"]) or "/"
        if not path.startswith("/"):
            path = "/" + path
        op_id = re.sub(r"\W+", "_", f"{ep['handler']}_{method}").strip("_")
        base_id, i = op_id, 2
        while op_id in op_ids:
            op_id, i = f"{base_id}_{i}", i + 1
        op_ids.add(op_id)
        op: dict[str, Any] = {"operationId": op_id, "summary": (ep.get("summary") or f"{ep['method']} {path}").split("\n")[0][:120]}
        if ep.get("tags"):
            op["tags"] = ep["tags"]
        params = []
        declared = set(re.findall(r"{(\w+)}", path))
        for p in ep.get("path_params", []):
            if p["name"] in declared:
                params.append({"name": p["name"], "in": "path", "required": True, "schema": schema_for(p.get("type"), comp_names) or {"type": "string"}})
        for missing in declared - {p["name"] for p in ep.get("path_params", [])}:
            params.append({"name": missing, "in": "path", "required": True, "schema": {"type": "string"}})
        for p in ep.get("query_params", []):
            q: dict[str, Any] = {"name": p["name"], "in": "query", "required": p.get("default") is None}
            s = schema_for(p.get("type"), comp_names)
            q["schema"] = s or {}
            params.append(q)
        if params:
            op["parameters"] = params
        body = ep.get("body")
        if body and method in {"post", "put", "patch", "delete"}:
            bschema = schema_for(body, comp_names) if not body.startswith("JSON object") else {"type": "object"}
            op["requestBody"] = {"required": True, "content": {"application/json": {"schema": bschema or {"type": "object"}}}}
        responses: dict[str, Any] = {}
        for r in ep.get("responses", []) or [{"status": "200", "description": "Successful response"}]:
            entry: dict[str, Any] = {"description": r.get("description") or "Response"}
            if r.get("schema") and r["status"] != "204":
                rs = schema_for(r["schema"], comp_names)
                if rs:
                    entry["content"] = {"application/json": {"schema": rs}}
            responses[str(r["status"])] = entry
        op["responses"] = responses
        paths.setdefault(path, {})[method] = op
    spec: dict[str, Any] = {
        "openapi": "3.0.3",
        "info": {"title": f"{project_name} API", "version": version,
                 "description": "Generated by DocuAgent AI from static analysis of the source code."},
        "paths": paths,
    }
    if components:
        spec["components"] = {"schemas": components}
    return spec, warnings


def validate_openapi(spec: dict) -> list[str]:
    try:
        from openapi_spec_validator import validate

        validate(spec)
        return []
    except Exception as exc:  # validator raises rich exceptions; keep the message
        return [str(exc).split("\n")[0][:500]]


def to_json(spec: dict) -> str:
    return json.dumps(spec, indent=2, ensure_ascii=False)


def to_yaml(spec: dict) -> str:
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)
