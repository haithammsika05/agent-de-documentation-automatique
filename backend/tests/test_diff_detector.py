"""Tests unitaires du Module 6 : diff_detector.py."""

from pathlib import Path

from app.analyzer.code_extractor import extract_project_code
from app.analyzer.endpoint_detector import detect_project_endpoints
from app.analyzer.file_scanner import scan_project
from app.detector.diff_detector import detect_discrepancies


def test_detect_missing_and_obsolete_discrepancies(tmp_path: Path) -> None:
    """Vérifie la détection d'un endpoint manquant dans le README et d'un endpoint obsolète."""
    (tmp_path / "README.md").write_text("# Demo\n- `DELETE /old-route`\n", encoding="utf-8")
    (tmp_path / "app.py").write_text(
        "@app.get('/items')\ndef list_items():\n    return []\n",
        encoding="utf-8",
    )

    scan = scan_project(tmp_path)
    extracted = extract_project_code(tmp_path, scan["python_files"])
    endpoints = detect_project_endpoints(tmp_path, scan["python_files"])
    diffs = detect_discrepancies(tmp_path, extracted, endpoints)

    types = {d["type"] for d in diffs}
    assert "missing" in types
    assert "obsolete" in types
