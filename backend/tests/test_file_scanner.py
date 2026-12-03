"""Tests unitaires du Module 1 : file_scanner.py."""

from pathlib import Path

import pytest

from app.analyzer.file_scanner import scan_project

SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def test_scan_sample_project() -> None:
    """Vérifie le parcours du projet de démonstration."""
    result = scan_project(SAMPLE_PROJECT)
    assert result["project_name"] == "sample_python_project"
    assert result["python_files_count"] >= 3
    assert "Python" in result["languages_detected"]
    assert "app/main.py" in result["python_files"]
    assert "app/services/user_service.py" in result["python_files"]
    assert len(result["tree"]) > 1


def test_scan_excludes_ignored_directories(tmp_path: Path) -> None:
    """Vérifie que les dossiers .git, .venv et __pycache__ sont exclus."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "ignored.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "app.cpython-311.pyc").write_bytes(b"00")

    result = scan_project(tmp_path)
    assert result["python_files"] == ["src/app.py"]
    assert ".venv" in result["excluded_dirs_found"]
    assert "__pycache__" in result["excluded_dirs_found"]


def test_scan_invalid_path_raises_value_error() -> None:
    """Vérifie qu'un chemin inexistant lève une ValueError."""
    with pytest.raises(ValueError, match="introuvable"):
        scan_project("chemin/inexistant/xyz")
