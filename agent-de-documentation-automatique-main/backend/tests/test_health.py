"""Tests de santé de l'API FastAPI AutoDoc AI."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check() -> None:
    """Vérifie que GET /health répond 200 avec le statut 'ok'."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "AutoDoc AI"


def test_swagger_docs_accessible() -> None:
    """Vérifie que la documentation interactive Swagger (/docs) est accessible."""
    response = client.get("/docs")
    assert response.status_code == 200
