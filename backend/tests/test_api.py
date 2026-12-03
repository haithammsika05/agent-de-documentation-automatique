"""Tests d'intégration de bout en bout, sécurité ZIP et cas limites de l'API AutoDoc AI."""

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def test_full_api_workflow_on_sample_project() -> None:
    """Teste import local -> analyse -> consultation -> écarts -> question RAG."""
    import_resp = client.post("/api/projects/import", data={"local_path": str(SAMPLE_PROJECT)})
    assert import_resp.status_code == 200
    project_id = import_resp.json()["project_id"]

    analyze_resp = client.post("/api/projects/analyze", json={"project_id": project_id})
    assert analyze_resp.status_code == 200
    assert analyze_resp.json()["status"] == "completed"
    assert analyze_resp.json()["statistics"]["endpoints"] == 2

    assert client.get(f"/api/projects/{project_id}").status_code == 200
    doc_resp = client.get(f"/api/projects/{project_id}/documentation")
    assert doc_resp.status_code == 200
    assert "UserService" in doc_resp.json()["content"]["modules"]

    assert client.get(f"/api/projects/{project_id}/discrepancies").status_code == 200

    ask_ok = client.post(
        f"/api/projects/{project_id}/ask",
        json={"question": "Où se trouve UserService ?"},
    )
    assert ask_ok.status_code == 200
    assert len(ask_ok.json()["sources"]) >= 1

    ask_unknown = client.post(
        f"/api/projects/{project_id}/ask",
        json={"question": "zzzz_element_inexistant_xyz"},
    )
    assert ask_unknown.status_code == 200
    assert ask_unknown.json()["sources"] == []


def test_zip_slip_protection() -> None:
    """Vérifie que l'API rejette une archive ZIP contenant une traversée de chemin (Zip Slip)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../evil.py", "print('hack')")
    buf.seek(0)

    resp = client.post(
        "/api/projects/import",
        files={"file": ("malicious.zip", buf, "application/zip")},
    )
    assert resp.status_code == 400
    assert "dangereux" in resp.json()["detail"].lower()


def test_api_error_handling() -> None:
    """Vérifie les codes d'erreur 400 et 404 sur des entrées invalides."""
    assert client.post("/api/projects/import", data={"local_path": "dossier/inexistant/xyz"}).status_code == 404
    assert client.post("/api/projects/analyze", json={"project_id": "inexistant"}).status_code == 404
    assert client.get("/api/projects/inexistant/documentation").status_code == 404
