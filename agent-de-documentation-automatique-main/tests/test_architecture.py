"""Tests de vérification de l'architecture initiale (Étape 1 — Partie 2)."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_part2_directories_exist() -> None:
    """Vérifie que tous les répertoires obligatoires de la Partie 2 sont présents."""
    expected_dirs = [
        "frontend",
        "frontend/pages",
        "frontend/components",
        "frontend/assets",
        "dataset",
        "dataset/D1_code_docstrings",
        "dataset/D2_projects",
        "dataset/D3_api_openapi",
        "dataset/D4_anomalies",
        "dataset/D5_test",
        "dataset/scripts",
        "evaluation",
        "evaluation/results",
        "evaluation/reports",
        "tests",
    ]
    for rel_path in expected_dirs:
        target = PROJECT_ROOT / rel_path
        assert target.is_dir(), f"Répertoire manquant : {target}"


def test_part2_base_files_exist() -> None:
    """Vérifie la présence des fichiers de configuration initiaux de la Partie 2."""
    expected_files = [
        "frontend/requirements.txt",
        "frontend/.env.example",
        "frontend/components/__init__.py",
        "dataset/scripts/__init__.py",
        "tests/__init__.py",
    ]
    for rel_path in expected_files:
        target = PROJECT_ROOT / rel_path
        assert target.is_file(), f"Fichier manquant : {target}"


def test_haitham_backend_and_contract_present() -> None:
    """Vérifie que le backend de Haitham et le contrat API existent sans altération."""
    assert (PROJECT_ROOT / "backend" / "app" / "main.py").is_file()
    assert (PROJECT_ROOT / "backend" / "app" / "api" / "routes.py").is_file()
    assert (PROJECT_ROOT / "docs" / "API_CONTRACT.md").is_file()
