"""Pont d'intégration entre les pages Streamlit et `frontend/api_client.py`."""

from __future__ import annotations

from typing import Any

from frontend.api_client import APIClientError, AutoDocAPIClient

BackendUnavailableError = APIClientError


def get_client(base_url: str | None = None) -> AutoDocAPIClient:
    """Retourne un client HTTP configuré pour le backend FastAPI."""
    return AutoDocAPIClient(base_url=base_url)


def _get_client(base_url: str | None = None) -> AutoDocAPIClient:
    return get_client(base_url)


def check_health(base_url: str) -> dict[str, Any]:
    return _get_client(base_url).health_check()


def import_zip(base_url: str, filename: str, file_bytes: bytes) -> dict[str, Any]:
    return _get_client(base_url).import_zip(filename=filename, file_bytes=file_bytes)


def import_github(base_url: str, github_url: str) -> dict[str, Any]:
    return _get_client(base_url).import_github(github_url=github_url)


def import_local(base_url: str, local_path: str) -> dict[str, Any]:
    return _get_client(base_url).import_local(local_path=local_path)


def analyze_project(
    base_url: str,
    project_id: str,
    incremental: bool = False,
    git_base_ref: str | None = None,
) -> dict[str, Any]:
    return _get_client(base_url).analyze_project(
        project_id=project_id,
        incremental=incremental,
        git_base_ref=git_base_ref,
    )


def get_project_info(base_url: str, project_id: str) -> dict[str, Any]:
    return _get_client(base_url).get_project_info(project_id=project_id)


def get_project_documentation(base_url: str, project_id: str) -> dict[str, Any]:
    return _get_client(base_url).get_documentation(project_id=project_id)


def get_project_discrepancies(base_url: str, project_id: str) -> dict[str, Any]:
    return _get_client(base_url).get_discrepancies(project_id=project_id)


def ask_project_question(base_url: str, project_id: str, question: str) -> dict[str, Any]:
    return _get_client(base_url).ask_question(project_id=project_id, question=question)
