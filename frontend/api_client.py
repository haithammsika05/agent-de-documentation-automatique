"""Client HTTP pour communiquer avec le backend FastAPI AutoDoc AI (Partie 1 — Haitham).

Conforme au contrat `docs/API_CONTRACT.md` :
- GET  /health
- POST /api/projects/import
- POST /api/projects/analyze
- GET  /api/projects/{project_id}
- GET  /api/projects/{project_id}/documentation
- GET  /api/projects/{project_id}/discrepancies
- POST /api/projects/{project_id}/ask
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

FRONTEND_DIR = Path(__file__).resolve().parent
load_dotenv(FRONTEND_DIR / ".env")


class APIClientError(RuntimeError):
    """Erreur structurée levée lors d'un appel au backend FastAPI."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class AutoDocAPIClient:
    """Client REST robuste gérant erreurs HTTP, timeouts, réseau et JSON invalides."""

    DOC_KEY_TO_FILENAME: dict[str, str] = {
        "readme": "README.md",
        "modules": "modules.md",
        "openapi_yaml": "openapi.yaml",
        "openapi_json": "openapi.json",
        "architecture": "architecture.md",
    }

    def __init__(
        self,
        base_url: str | None = None,
        timeout_sec: float | None = None,
        session: requests.Session | None = None,
    ) -> None:
        env_url = os.getenv("BACKEND_URL", "http://localhost:8000")
        env_timeout = float(os.getenv("REQUEST_TIMEOUT_SEC", "30"))
        self.base_url = (base_url or env_url).strip().rstrip("/")
        self.timeout_sec = float(timeout_sec if timeout_sec is not None else env_timeout)
        self.session = session or requests.Session()

    def _request(self, method: str, endpoint: str, **kwargs: Any) -> dict[str, Any]:
        """Exécute une requête HTTP et retourne un dictionnaire JSON validé."""
        url = f"{self.base_url}{endpoint}"
        timeout = kwargs.pop("timeout", self.timeout_sec)
        try:
            response = self.session.request(method=method, url=url, timeout=timeout, **kwargs)
        except (requests.exceptions.ConnectTimeout, requests.exceptions.ConnectionError) as exc:
            raise APIClientError(
                f"Impossible de joindre le backend FastAPI sur {self.base_url}. "
                "Vérifiez que le serveur uvicorn est démarré."
            ) from exc
        except requests.exceptions.Timeout as exc:
            raise APIClientError(
                f"Temps d'attente dépassé ({timeout}s) lors de l'appel à {url}."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise APIClientError(f"Erreur réseau lors de l'appel à {url} : {exc}") from exc

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            raise APIClientError(
                f"Erreur HTTP {response.status_code} sur {endpoint} : {detail}",
                status_code=response.status_code,
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise APIClientError(
                f"Réponse JSON invalide reçue depuis {endpoint}.",
                status_code=response.status_code,
            ) from exc

        if not isinstance(payload, dict):
            raise APIClientError(
                f"Format JSON inattendu depuis {endpoint} (objet JSON attendu).",
                status_code=response.status_code,
            )
        return payload

    @staticmethod
    def _extract_error_detail(response: requests.Response) -> str:
        """Extrait le champ `detail` d'une erreur FastAPI ou retourne le texte brut."""
        try:
            data = response.json()
            if isinstance(data, dict) and "detail" in data:
                return str(data["detail"])
        except ValueError:
            pass
        text = response.text.strip()
        return text[:300] if text else response.reason or "Erreur serveur"

    def health_check(self) -> dict[str, Any]:
        """Appelle `GET /health`."""
        return self._request("GET", "/health")

    def import_zip(self, filename: str, file_bytes: bytes) -> dict[str, Any]:
        """Appelle `POST /api/projects/import` avec une archive ZIP multipart."""
        files = {"file": (filename, file_bytes, "application/zip")}
        return self._request("POST", "/api/projects/import", files=files, timeout=max(self.timeout_sec, 60.0))

    def import_local(self, local_path: str) -> dict[str, Any]:
        """Appelle `POST /api/projects/import` avec un chemin local (formulaire)."""
        return self._request("POST", "/api/projects/import", data={"local_path": local_path})

    def import_github(self, github_url: str) -> dict[str, Any]:
        """Appelle `POST /api/projects/import` avec une URL GitHub (formulaire)."""
        return self._request(
            "POST",
            "/api/projects/import",
            data={"github_url": github_url},
            timeout=max(self.timeout_sec, 75.0),
        )

    def analyze_project(
        self,
        project_id: str,
        incremental: bool = False,
        git_base_ref: str | None = None,
    ) -> dict[str, Any]:
        """Appelle `POST /api/projects/analyze`."""
        body: dict[str, Any] = {"project_id": project_id, "incremental": incremental}
        if git_base_ref:
            body["git_base_ref"] = git_base_ref
        return self._request(
            "POST",
            "/api/projects/analyze",
            json=body,
            timeout=max(self.timeout_sec, 120.0),
        )

    def get_project_info(self, project_id: str) -> dict[str, Any]:
        """Appelle `GET /api/projects/{project_id}`."""
        return self._request("GET", f"/api/projects/{project_id}")

    def get_documentation(self, project_id: str) -> dict[str, Any]:
        """Appelle `GET /api/projects/{project_id}/documentation`."""
        return self._request("GET", f"/api/projects/{project_id}/documentation")

    def get_discrepancies(self, project_id: str) -> dict[str, Any]:
        """Appelle `GET /api/projects/{project_id}/discrepancies`."""
        return self._request("GET", f"/api/projects/{project_id}/discrepancies")

    def ask_question(self, project_id: str, question: str) -> dict[str, Any]:
        """Appelle `POST /api/projects/{project_id}/ask`."""
        return self._request(
            "POST",
            f"/api/projects/{project_id}/ask",
            json={"question": question},
        )

    def download_document_bytes(self, project_id: str, doc_key: str) -> tuple[str, bytes]:
        """Prépare un document généré pour le téléchargement (`(nom_fichier, octets_utf8)`)."""
        if doc_key not in self.DOC_KEY_TO_FILENAME:
            raise APIClientError(f"Type de document inconnu : {doc_key}")
        payload = self.get_documentation(project_id)
        content = payload.get("content", {})
        text = content.get(doc_key)
        if not isinstance(text, str):
            raise APIClientError(f"Contenu indisponible pour `{doc_key}`.")
        return self.DOC_KEY_TO_FILENAME[doc_key], text.encode("utf-8")
