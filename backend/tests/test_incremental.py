"""Tests unitaires pour l'analyse incrémentale (file_hasher & change_detector)."""

from pathlib import Path

from app.incremental.change_detector import detect_file_changes
from app.incremental.file_hasher import compute_project_hashes


def test_incremental_change_detection(tmp_path: Path) -> None:
    """Vérifie la détection des fichiers ajoutés, modifiés et supprimés."""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("y = 2\n", encoding="utf-8")

    h1 = compute_project_hashes(tmp_path, ["a.py", "b.py"])

    # Modification de a.py, suppression de b.py, ajout de c.py
    (tmp_path / "a.py").write_text("x = 99\n", encoding="utf-8")
    (tmp_path / "b.py").unlink()
    (tmp_path / "c.py").write_text("z = 3\n", encoding="utf-8")

    h2 = compute_project_hashes(tmp_path, ["a.py", "c.py"])
    changes = detect_file_changes(h1, h2)

    assert changes["added"] == ["c.py"]
    assert changes["modified"] == ["a.py"]
    assert changes["deleted"] == ["b.py"]
