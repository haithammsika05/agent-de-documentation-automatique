"""Tests unitaires du Module 4 (générateurs) et Module 5 (LLM agent)."""

from pathlib import Path

from app.analyzer.code_extractor import extract_project_code
from app.analyzer.endpoint_detector import detect_project_endpoints
from app.analyzer.file_scanner import scan_project
from app.generator.architecture_generator import generate_architecture_doc
from app.generator.markdown_generator import generate_modules_markdown
from app.generator.openapi_generator import (
    export_openapi_formats,
    generate_openapi_spec,
    validate_openapi_spec,
)
from app.generator.readme_generator import generate_readme

SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def test_all_generators_on_sample_project() -> None:
    """Vérifie la génération Markdown, README, OpenAPI (JSON/YAML) et Mermaid."""
    scan = scan_project(SAMPLE_PROJECT)
    extracted = extract_project_code(SAMPLE_PROJECT, scan["python_files"])
    endpoints = detect_project_endpoints(SAMPLE_PROJECT, scan["python_files"])

    modules_md = generate_modules_markdown(extracted)
    assert "UserService" in modules_md
    assert "get_user" in modules_md

    readme_md = generate_readme(scan, extracted, endpoints)
    assert "# sample_python_project" in readme_md
    assert "/users/{user_id}" in readme_md

    spec = generate_openapi_spec(scan["project_name"], endpoints)
    is_valid, errors = validate_openapi_spec(spec)
    assert is_valid and not errors
    json_str, yaml_str = export_openapi_formats(spec)
    assert '"openapi": "3.0.3"' in json_str
    assert "openapi: 3.0.3" in yaml_str

    arch_md = generate_architecture_doc(scan, extracted, endpoints)
    assert "```mermaid" in arch_md
    assert "flowchart TD" in arch_md
    assert "app/main.py" in arch_md
    assert "app/services/user_service.py" in arch_md


def test_openapi_schemas_types_and_llm_retry(monkeypatch) -> None:
    """Vérifie la génération components.schemas, les types et le retry OpenAPI via LLM."""
    import json
    from app.core.config import Settings
    from app.generator.llm_agent import LLMAgent

    scan = scan_project(SAMPLE_PROJECT)
    endpoints = detect_project_endpoints(SAMPLE_PROJECT, scan["python_files"])
    assert "CreateUserRequest" in endpoints["schemas"]

    spec = generate_openapi_spec(scan["project_name"], endpoints)
    assert "components" in spec and "CreateUserRequest" in spec["components"]["schemas"]
    get_params = spec["paths"]["/users/{user_id}"]["get"]["parameters"]
    assert get_params[0]["schema"]["type"] == "integer"

    calls: list[str] = []

    def _fake_generate(self, prompt: str, system=None, json_mode=False, temperature=None):
        calls.append(prompt)
        if len(calls) == 1:
            # 1ère tentative invalide : invente une route absente de l'AST
            return json.dumps({"openapi": "3.0.3", "paths": {"/fake": {}}})
        return json.dumps(
            {
                "openapi": "3.0.3",
                "paths": {
                    "/users/{user_id}": {"get": {"summary": "Get user", "tags": ["users"]}},
                    "/users": {"post": {"summary": "Create user", "tags": ["users"]}},
                },
            }
        )

    monkeypatch.setattr(LLMAgent, "generate_text", _fake_generate)
    agent = LLMAgent(Settings(_env_file=None, llm_provider="ollama"))
    enriched = generate_openapi_spec("Sample", endpoints, agent=agent, max_retries=2)
    assert len(calls) == 2
    assert enriched["paths"]["/users/{user_id}"]["get"]["summary"] == "Get user"


def test_readme_update_preserves_custom_sections_and_computes_diff() -> None:
    """Vérifie la mise à jour d'un README existant et la génération du diff avant/après."""
    from app.generator.readme_generator import compute_readme_diff

    scan = scan_project(SAMPLE_PROJECT)
    extracted = extract_project_code(SAMPLE_PROJECT, scan["python_files"])
    endpoints = detect_project_endpoints(SAMPLE_PROJECT, scan["python_files"])

    before = "# Mon Projet\n\n## Licence\nMIT\n"
    updated = generate_readme(scan, extracted, endpoints, existing_readme=before)
    assert "## Licence" in updated
    assert "MIT" in updated
    assert "/users/{user_id}" in updated
    diff = compute_readme_diff(before, updated)
    assert "--- README.md (avant)" in diff
    assert "+++ README.md (après AutoDoc AI)" in diff
