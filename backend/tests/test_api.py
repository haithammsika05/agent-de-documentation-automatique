"""Tests d'intégration de bout en bout de l'API FastAPI AutoDoc AI."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def test_full_api_workflow_on_sample_project() -> None:
    """Teste import local -> analyse -> consultation -> écarts -> question RAG."""
    # 1. Importation du projet de démonstration
    import_resp = client.post(
        "/api/projects/import",
        data={"local_path": str(SAMPLE_PROJECT)},
    )
    assert import_resp.status_code == 200
    project_id = import_resp.json()["project_id"]

    # 2. Lancement de l'analyse complète
    analyze_resp = client.post(
        "/api/projects/analyze",
        json={"project_id": project_id},
    )
    assert analyze_resp.status_code == 200
    analyze_data = analyze_resp.json()
    assert analyze_data["status"] == "completed"
    assert analyze_data["statistics"]["endpoints"] == 2

    # 3. Récupération des informations et de la documentation
    info_resp = client.get(f"/api/projects/{project_id}")
    assert info_resp.status_code == 200

    doc_resp = client.get(f"/api/projects/{project_id}/documentation")
    assert doc_resp.status_code == 200
    assert "UserService" in doc_resp.json()["content"]["modules"]

    # 4. Récupération des écarts
    diff_resp = client.get(f"/api/projects/{project_id}/discrepancies")
    assert diff_resp.status_code == 200

    # 5. Question RAG
    ask_resp = client.post(
        f"/api/projects/{project_id}/ask",
        json={"question": "Où se trouve UserService ?"},
    )
    assert ask_resp.status_code == 200
    assert len(ask_resp.json()["sources"]) >= 1
