"""Tests automatisés de l'interface Streamlit et des composants (Étape 5)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from frontend.components.data_loader import load_dataset_statistics, load_subdataset_rows
from frontend.components.state import compute_coverage_rate

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJECT_ROOT / "frontend"


def test_streamlit_pages_exist() -> None:
    """Vérifie que l'entrypoint et les 7 pages obligatoires existent."""
    expected = [
        FRONTEND_DIR / "app.py",
        FRONTEND_DIR / "pages" / "1_Accueil.py",
        FRONTEND_DIR / "pages" / "2_Importer_Projet.py",
        FRONTEND_DIR / "pages" / "3_Analyse.py",
        FRONTEND_DIR / "pages" / "4_Documentation.py",
        FRONTEND_DIR / "pages" / "5_Ecarts.py",
        FRONTEND_DIR / "pages" / "6_Dashboard.py",
        FRONTEND_DIR / "pages" / "7_Dataset.py",
    ]
    for path in expected:
        assert path.is_file(), f"Page Streamlit manquante : {path}"


def test_compute_coverage_rate() -> None:
    """Vérifie le calcul réel du taux de couverture documentaire."""
    stats = {"functions": 8, "classes": 2, "endpoints": 0}
    discrepancies = [
        {"type": "missing", "element": "fn_a"},
        {"type": "missing", "element": "fn_b"},
        {"type": "obsolete", "element": "GET /old"},
    ]
    assert compute_coverage_rate(stats, discrepancies) == 80.0
    assert compute_coverage_rate({"functions": 0, "classes": 0, "endpoints": 0}, []) is None


def test_dataset_loader_reads_real_statistics() -> None:
    """Vérifie que le chargeur frontend lit les vraies statistiques JSON."""
    stats = load_dataset_statistics()
    assert stats is not None
    assert stats["counts"]["D1_code_docstrings"] == 182
    assert len(load_subdataset_rows("D1 — Code & Docstrings", limit=5)) == 5


def test_streamlit_pages_render_without_exception() -> None:
    """Exécute `app.py` et les 7 pages via Streamlit AppTest sans exception."""
    scripts = [
        FRONTEND_DIR / "app.py",
        FRONTEND_DIR / "pages" / "1_Accueil.py",
        FRONTEND_DIR / "pages" / "2_Importer_Projet.py",
        FRONTEND_DIR / "pages" / "3_Analyse.py",
        FRONTEND_DIR / "pages" / "4_Documentation.py",
        FRONTEND_DIR / "pages" / "5_Ecarts.py",
        FRONTEND_DIR / "pages" / "6_Dashboard.py",
        FRONTEND_DIR / "pages" / "7_Dataset.py",
    ]
    for script in scripts:
        at = AppTest.from_file(str(script), default_timeout=15)
        at.run()
        assert not at.exception, f"Exception dans {script.name}: {at.exception}"
