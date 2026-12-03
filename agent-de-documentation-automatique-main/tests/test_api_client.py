"""Tests d'intégration et gestion d'erreurs du client API `AutoDocAPIClient` (Étape 6)."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from frontend.api_client import APIClientError, AutoDocAPIClient


class _ContractMockHandler(BaseHTTPRequestHandler):
    """Serveur HTTP local temporaire respectant `docs/API_CONTRACT.md` pour tester le client."""

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "app": "AutoDoc AI", "version": "0.1.0", "environment": "test"})
        elif self.path == "/api/projects/p123":
            self._send_json(200, {"project_id": "p123", "project_name": "demo", "status": "completed"})
        elif self.path == "/api/projects/p123/documentation":
            self._send_json(
                200,
                {
                    "project_id": "p123",
                    "documentation": {"readme": "README.md"},
                    "content": {
                        "readme": "# Demo README",
                        "modules": "# Modules",
                        "openapi_yaml": "openapi: 3.0.3",
                        "openapi_json": '{"openapi": "3.0.3"}',
                        "architecture": "```mermaid\ngraph TD\nA-->B\n```",
                    },
                },
            )
        elif self.path == "/api/projects/p123/discrepancies":
            self._send_json(200, {"project_id": "p123", "total_discrepancies": 1, "discrepancies": [{"id": "DISC-001", "type": "missing"}]})
        elif self.path == "/api/projects/unknown":
            self._send_json(404, {"detail": "Projet introuvable : unknown"})
        elif self.path == "/invalid-json":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"not-valid-json")
        elif self.path == "/slow":
            time.sleep(0.6)
            self._send_json(200, {"status": "ok"})
        else:
            self._send_json(404, {"detail": "Not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(length)
        if self.path == "/api/projects/import":
            self._send_json(200, {"project_id": "p123", "project_name": "demo", "source_type": "zip", "status": "imported"})
        elif self.path == "/api/projects/analyze":
            self._send_json(
                200,
                {
                    "project_id": "p123",
                    "project_name": "demo",
                    "status": "completed",
                    "processing_time_sec": 0.05,
                    "statistics": {"files_analyzed": 2, "functions": 4, "classes": 1, "endpoints": 1},
                    "documentation": {"readme": "README.md", "modules": "modules.md", "openapi": "openapi.yaml", "architecture": "architecture.md"},
                    "discrepancies": [],
                },
            )
        elif self.path == "/api/projects/p123/ask":
            self._send_json(200, {"answer": "UserService est dans app.py", "sources": [{"file_path": "app.py", "start_line": 1, "end_line": 10, "excerpt": "class UserService:"}]})
        else:
            self._send_json(400, {"detail": "Requête invalide"})


@pytest.fixture()
def mock_backend_url():
    server = HTTPServer(("127.0.0.1", 0), _ContractMockHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def test_api_client_full_workflow(mock_backend_url: str) -> None:
    """Vérifie les 7 endpoints du contrat API et le téléchargement des documents."""
    client = AutoDocAPIClient(base_url=mock_backend_url, timeout_sec=5)

    assert client.health_check()["status"] == "ok"
    assert client.import_zip("demo.zip", b"PK\x03\x04")["project_id"] == "p123"
    assert client.import_local("/tmp/demo")["project_id"] == "p123"
    assert client.import_github("https://github.com/pallets/flask")["project_id"] == "p123"

    analysis = client.analyze_project("p123")
    assert analysis["status"] == "completed"
    assert analysis["statistics"]["functions"] == 4

    assert client.get_project_info("p123")["project_name"] == "demo"
    assert client.get_discrepancies("p123")["total_discrepancies"] == 1
    assert "UserService" in client.ask_question("p123", "Où est UserService ?")["answer"]

    fname, content = client.download_document_bytes("p123", "readme")
    assert fname == "README.md"
    assert content == b"# Demo README"


def test_api_client_error_handling(mock_backend_url: str) -> None:
    """Vérifie la gestion des erreurs 404, JSON invalide, timeout et connexion."""
    client = AutoDocAPIClient(base_url=mock_backend_url, timeout_sec=0.2)

    with pytest.raises(APIClientError) as exc_404:
        client.get_project_info("unknown")
    assert exc_404.value.status_code == 404
    assert "Projet introuvable" in str(exc_404.value)

    with pytest.raises(APIClientError, match="JSON invalide"):
        client._request("GET", "/invalid-json")

    with pytest.raises(APIClientError, match="Temps d'attente dépassé"):
        client._request("GET", "/slow")

    offline_client = AutoDocAPIClient(base_url="http://127.0.0.1:59999", timeout_sec=0.5)
    with pytest.raises(APIClientError, match="Impossible de joindre le backend"):
        offline_client.health_check()
