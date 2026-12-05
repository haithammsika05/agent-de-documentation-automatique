"""Tests unitaires pour l'analyse incrémentale (SHA-256, git diff, AnalysisService et CLI)."""

import subprocess
from pathlib import Path

from app.cli import main as cli_main
from app.incremental.change_detector import detect_file_changes, detect_git_diff_changes
from app.incremental.file_hasher import compute_project_hashes
from app.services.analysis_service import AnalysisService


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


def test_git_diff_incremental_service_and_cli(tmp_path: Path) -> None:
    """Vérifie le mode incrémental git diff avec AnalysisService et la CLI."""
    repo = tmp_path / "demo_repo"
    repo.mkdir()
    (repo / "mod_a.py").write_text('def alpha() -> int:\n    """Alpha."""\n    return 1\n', encoding="utf-8")
    (repo / "mod_b.py").write_text('def beta() -> int:\n    """Beta."""\n    return 2\n', encoding="utf-8")

    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "ci@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "CI"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

    state_dir = tmp_path / "state"
    svc = AnalysisService(output_base_dir=state_dir)
    svc.register_project("repo1", repo, "local")
    first = svc.analyze_project("repo1", incremental=True, git_base_ref="HEAD~1")
    assert first["incremental"]["reprocessed_files"] == 2

    # Deuxième commit : seul mod_b.py est modifié
    (repo / "mod_b.py").write_text(
        'def beta() -> int:\n    """Beta."""\n    return 2\n\ndef gamma() -> int:\n    """Gamma."""\n    return 3\n',
        encoding="utf-8",
    )
    subprocess.run(["git", "add", "mod_b.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-m", "update mod_b"], cwd=repo, check=True, capture_output=True)

    git_changes = detect_git_diff_changes(repo, base_ref="HEAD~1")
    assert git_changes is not None
    assert git_changes["modified"] == ["mod_b.py"]

    second = svc.analyze_project("repo1", incremental=True, git_base_ref="HEAD~1")
    assert second["incremental"]["strategy"] == "git_diff:HEAD~1"
    assert second["incremental"]["reprocessed_files"] == 1
    assert second["incremental"]["reused_files"] == 1
    assert second["statistics"]["functions"] == 3

    out_dir = tmp_path / "cli_out"
    code = cli_main(
        [
            "--path",
            str(repo),
            "--incremental",
            "--base-ref",
            "HEAD~1",
            "--output",
            str(out_dir),
            "--state-dir",
            str(state_dir),
            "--provider",
            "none",
        ]
    )
    assert code == 0
    assert (out_dir / "README.md").is_file()
    assert (out_dir / "openapi.yaml").is_file()
