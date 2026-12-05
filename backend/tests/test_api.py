"""Tests d'intégration de bout en bout, sécurité ZIP et cas limites de l'API AutoDoc AI."""

import io
import shutil
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.api import routes as api_routes
from app.main import app
from app.services.analysis_service import AnalysisService

client = TestClient(app)
SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def _cleanup_project_artifacts(project_id: str) -> None:
    shutil.rmtree(api_routes.service.output_dir / project_id, ignore_errors=True)
    shutil.rmtree(api_routes.IMPORTS_DIR / project_id, ignore_errors=True)
    api_routes.service.projects.pop(project_id, None)
    api_routes.service.rags.pop(project_id, None)


def test_full_api_workflow_on_sample_project() -> None:
    """Teste import local -> analyse -> consultation -> écarts -> question RAG."""
    import_resp = client.post("/api/projects/import", data={"local_path": str(SAMPLE_PROJECT)})
    assert import_resp.status_code == 200
    project_id = import_resp.json()["project_id"]

    try:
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
    finally:
        _cleanup_project_artifacts(project_id)


def test_import_json_and_zip_upload() -> None:
    """Vérifie l'importation par JSON (`application/json`) et par archive ZIP valide."""
    json_resp = client.post("/api/projects/import", json={"local_path": str(SAMPLE_PROJECT)})
    assert json_resp.status_code == 200
    pid_json = json_resp.json()["project_id"]
    _cleanup_project_artifacts(pid_json)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("pkg/demo.py", "def ping() -> str:\n    return 'pong'\n")
    buf.seek(0)
    zip_resp = client.post(
        "/api/projects/import",
        files={"file": ("demo_proj.zip", buf, "application/zip")},
    )
    assert zip_resp.status_code == 200
    assert zip_resp.json()["project_name"] == "demo_proj"
    _cleanup_project_artifacts(zip_resp.json()["project_id"])


def test_zip_slip_protection() -> None:
    """Vérifie que l'API rejette une archive ZIP contenant une traversée de chemin ou un symlink."""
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

    # Archive avec lien symbolique UNIX
    sym_buf = io.BytesIO()
    with zipfile.ZipFile(sym_buf, "w") as zf:
        info = zipfile.ZipInfo("link.py")
        info.external_attr = (0o120777 << 16)
        zf.writestr(info, "/etc/passwd")
    sym_buf.seek(0)

    sym_resp = client.post(
        "/api/projects/import",
        files={"file": ("symlink.zip", sym_buf, "application/zip")},
    )
    assert sym_resp.status_code == 400
    assert "symbolique" in sym_resp.json()["detail"].lower()


def test_api_error_handling() -> None:
    """Vérifie les codes d'erreur 400 et 404 sur des entrées invalides."""
    assert client.post("/api/projects/import", data={"local_path": "dossier/inexistant/xyz"}).status_code == 404
    assert client.post("/api/projects/import", data={"github_url": "https://evil.example.com/a/b"}).status_code == 400
    assert client.post("/api/projects/analyze", json={"project_id": "inexistant"}).status_code == 404
    assert client.get("/api/projects/inexistant/documentation").status_code == 404


def test_analysis_service_persists_and_reloads(tmp_path: Path) -> None:
    """Vérifie la persistance sur disque et la réindexation RAG après redémarrage."""
    svc1 = AnalysisService(output_base_dir=tmp_path)
    svc1.register_project("proj1", SAMPLE_PROJECT, "local")
    res = svc1.analyze_project("proj1")
    assert res["status"] == "completed"

    svc2 = AnalysisService(output_base_dir=tmp_path)
    assert "proj1" in svc2.projects
    assert "documentation_content" in svc2.projects["proj1"]
    rag_res = svc2.ask_project("proj1", "UserService")
    assert len(rag_res["sources"]) >= 1
