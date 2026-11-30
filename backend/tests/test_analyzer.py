
from pathlib import Path

from app.analyzer.python_analyzer import analyze_project
from app.analyzer.api_analyzer import analyze_project_apis
from app.analyzer.architecture_analyzer import (
    analyze_architecture,
    generate_architecture_document,
)


def test_python_analyzer_detects_project(tmp_path):
    project = tmp_path / "sample"
    project.mkdir()

    (project / "main.py").write_text(
        'def hello():\n    return "Hello"\n',
        encoding="utf-8",
    )

    result = analyze_project(str(project))

    assert result["project_name"] == "sample"
    assert result["total_files"] >= 1
    assert result["total_functions"] >= 1


def test_api_analyzer_detects_fastapi_route(tmp_path):
    project = tmp_path / "sample"
    project.mkdir()

    (project / "main.py").write_text(
        'from fastapi import FastAPI\n'
        'app = FastAPI()\n'
        '@app.get("/hello")\n'
        'def hello():\n'
        '    return {"message": "hello"}\n',
        encoding="utf-8",
    )

    result = analyze_project_apis(str(project))

    assert result["total_routes"] == 1
    assert result["routes"][0]["method"] == "GET"
    assert result["routes"][0]["path"] == "/hello"


def test_architecture_analyzer_detects_module(tmp_path):
    project = tmp_path / "sample"
    project.mkdir()

    (project / "main.py").write_text(
        'def hello():\n    return "Hello"\n',
        encoding="utf-8",
    )

    result = analyze_architecture(str(project))

    assert result["total_python_files"] == 1
    assert result["total_modules"] >= 1


def test_architecture_document_is_generated(tmp_path):
    project = tmp_path / "sample"
    project.mkdir()

    (project / "main.py").write_text(
        'def hello():\n    return "Hello"\n',
        encoding="utf-8",
    )

    result = analyze_architecture(str(project))
    output = tmp_path / "ARCHITECTURE.md"

    generated_path = generate_architecture_document(
        result, str(output)
    )

    assert Path(generated_path).exists()
    assert output.read_text(encoding="utf-8").strip()
