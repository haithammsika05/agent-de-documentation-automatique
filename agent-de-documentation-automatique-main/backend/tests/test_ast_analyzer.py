"""Tests unitaires du Module 2 : ast_analyzer.py et code_extractor.py."""

from pathlib import Path

from app.analyzer.ast_analyzer import analyze_python_source
from app.analyzer.code_extractor import extract_project_code
from app.analyzer.file_scanner import scan_project

SAMPLE_PROJECT = Path(__file__).resolve().parents[1] / "examples" / "sample_python_project"


def test_analyze_valid_python_source() -> None:
    """Vérifie l'extraction des fonctions, classes, méthodes, types et docstrings."""
    code = '''"""Module test."""
import os
from typing import Optional

class Demo(Base):
    """Classe de démo."""
    count: int = 0

    def compute(self, x: int, y: int = 2) -> int:
        """Calcule la somme."""
        return x + y

def helper(name: str) -> Optional[str]:
    """Fonction utilitaire."""
    def inner():
        pass
    return name
'''
    result = analyze_python_source(code, "demo.py")
    assert result["status"] == "success"
    assert "os" in result["imports"]
    assert len(result["classes"]) == 1
    cls = result["classes"][0]
    assert cls["name"] == "Demo"
    assert cls["bases"] == ["Base"]
    assert cls["methods"][0]["name"] == "compute"
    assert len(result["functions"]) == 1
    assert result["functions"][0]["name"] == "helper"
    assert result["functions"][0]["nested_functions"] == ["inner"]


def test_analyze_empty_and_syntax_error() -> None:
    """Vérifie la gestion des fichiers vides et des erreurs de syntaxe."""
    empty_res = analyze_python_source("   \n", "empty.py")
    assert empty_res["status"] == "empty"

    err_res = analyze_python_source("def broken(:\n    pass", "broken.py")
    assert err_res["status"] == "syntax_error"
    assert err_res["error"] is not None


def test_extract_sample_project() -> None:
    """Vérifie l'extraction complète sur sample_python_project."""
    scan = scan_project(SAMPLE_PROJECT)
    extracted = extract_project_code(SAMPLE_PROJECT, scan["python_files"])
    assert extracted["modules_analyzed"] >= 3
    assert extracted["total_classes"] >= 2
    assert extracted["total_functions"] >= 3
