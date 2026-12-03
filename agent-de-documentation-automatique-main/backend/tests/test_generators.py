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
