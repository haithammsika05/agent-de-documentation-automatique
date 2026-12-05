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


def test_detect_multi_method_flask_param_and_signature_discrepancies(tmp_path: Path) -> None:
    """Vérifie la détection multi-méthodes, routes Flask <id>, paramètres obsolètes et contradictions."""
    (tmp_path / "README.md").write_text(
        "# API\n- `GET /items/<id>`\n- `POST /orders`\n"
        "Fonction `clean_data` : supprime définitivement toutes les données et retourne toujours None.\n",
        encoding="utf-8",
    )
    (tmp_path / "api.py").write_text(
        '''@app.route("/items/<id>", methods=["GET", "DELETE"])
def handle_item(id: int) -> dict:
    """Gère un item."""
    return {}

@app.post("/orders")
def create_order(strict_mode: bool = False) -> dict:
    """Crée une commande."""
    return {}

def clean_data(x: int) -> int:
    """Nettoie un entier."""
    return x
''',
        encoding="utf-8",
    )

    scan = scan_project(tmp_path)
    extracted = extract_project_code(tmp_path, scan["python_files"])
    endpoints = detect_project_endpoints(tmp_path, scan["python_files"])
    diffs = detect_discrepancies(tmp_path, extracted, endpoints)

    by_elem = {(d["element"], d["type"]) for d in diffs}
    assert ("GET /items/<id>", "coherent") in by_elem
    assert ("DELETE /items/<id>", "missing") in by_elem
    assert ("create_order", "obsolete") in by_elem
    assert ("clean_data", "incorrect") in by_elem


def test_detect_obsolete_signature_mismatch_in_readme(tmp_path: Path) -> None:
    """Vérifie la détection d'une signature obsolète documentée dans README.md."""
    (tmp_path / "README.md").write_text("# Demo\nUtilisation : `process_data(items)`\n", encoding="utf-8")
    (tmp_path / "proc.py").write_text(
        'def process_data(items: list, dry_run: bool = False) -> list:\n    """Traite les items."""\n    return items\n',
        encoding="utf-8",
    )
    scan = scan_project(tmp_path)
    extracted = extract_project_code(tmp_path, scan["python_files"])
    endpoints = detect_project_endpoints(tmp_path, scan["python_files"])
    diffs = detect_discrepancies(tmp_path, extracted, endpoints)
    assert any(d["element"] == "process_data" and d["type"] == "obsolete" for d in diffs)
