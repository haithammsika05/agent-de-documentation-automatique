"""Tests unitaires du Module 3 : endpoint_detector.py."""

from pathlib import Path

from app.analyzer.endpoint_detector import detect_endpoints_in_source, detect_project_endpoints
from app.analyzer.file_scanner import scan_project

SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def test_detect_fastapi_and_flask_endpoints() -> None:
    """Vérifie la détection des routes FastAPI et Flask."""
    code = '''
from fastapi import FastAPI
from pydantic import BaseModel

class Item(BaseModel):
    name: str

@app.get("/items/{item_id}")
def get_item(item_id: int, q: str = "") -> dict:
    """Récupère un item."""
    return {}

@app.post("/items")
def create_item(item: Item):
    return item

@app.route("/legacy", methods=["GET", "POST"])
def legacy_route():
    return "ok"
'''
    endpoints = detect_endpoints_in_source(code, "api.py", pydantic_models={"Item"})
    assert len(endpoints) == 4
    assert endpoints[0]["framework"] == "FastAPI"
    assert endpoints[0]["method"] == "GET"
    assert endpoints[0]["path_parameters"] == ["item_id"]
    assert endpoints[1]["request_body"] == "Item"
    assert endpoints[2]["framework"] == "Flask"
    assert {endpoints[2]["method"], endpoints[3]["method"]} == {"GET", "POST"}


def test_detect_sample_project_endpoints() -> None:
    """Vérifie la détection sur sample_python_project."""
    scan = scan_project(SAMPLE_PROJECT)
    result = detect_project_endpoints(SAMPLE_PROJECT, scan["python_files"])
    assert result["total_endpoints"] == 2
    paths = {ep["path"] for ep in result["endpoints"]}
    assert "/users/{user_id}" in paths
    assert "/users" in paths


def test_detect_router_prefix_and_status_code() -> None:
    """Vérifie l'extraction des préfixes APIRouter et du status_code."""
    code = '''
from fastapi import APIRouter

router = APIRouter(prefix="/v1")

@router.post("/items", status_code=201)
def add_item(title: str) -> dict:
    """Ajoute un item."""
    return {"title": title}
'''
    endpoints = detect_endpoints_in_source(code, "routes.py")
    assert len(endpoints) == 1
    assert endpoints[0]["path"] == "/v1/items"
    assert endpoints[0]["status_code"] == 201
