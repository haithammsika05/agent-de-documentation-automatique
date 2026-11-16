"""Tests de fumée du squelette exécutable (Semaine 1 - S1-4)."""

from src.main import get_project_status, main


def test_get_project_status() -> None:
    """Vérifie que le statut du squelette retourne les clés attendues."""
    status = get_project_status()
    assert status["status"] == "ok"
    assert status["project"] == "Agent de documentation automatique"
    assert status["model"] == "qwen2.5-coder:7b"


def test_main_exit_code() -> None:
    """Vérifie que le point d'entrée principal s'exécute sans erreur."""
    assert main() == 0
