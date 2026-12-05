"""Tests unitaires pour l'extraction de commentaires Python et l'analyse tree-sitter JS/TS."""

from __future__ import annotations

from pathlib import Path

from app.analyzer.ast_analyzer import analyze_python_source
from app.analyzer.code_extractor import extract_project_code
from app.analyzer.endpoint_detector import detect_project_endpoints
from app.analyzer.file_scanner import scan_project
from app.analyzer.ts_analyzer import analyze_js_ts_source, extract_js_ts_endpoints
from app.generator.markdown_generator import generate_modules_markdown


def test_python_comment_extraction() -> None:
    """Vérifie l'extraction des commentaires Python avec numéros de ligne."""
    code = '''# Configuration initiale
def calc(x: int) -> int:
    # Double la valeur
    return x * 2
'''
    res = analyze_python_source(code, "calc.py")
    assert res["language"] == "Python"
    assert len(res["comments"]) == 2
    assert res["comments"][0] == {"line": 1, "text": "Configuration initiale"}
    assert res["comments"][1] == {"line": 3, "text": "Double la valeur"}


def test_typescript_tree_sitter_analysis() -> None:
    """Vérifie l'extraction statique JS/TS via tree-sitter sans exécution."""
    ts_code = '''/** Service utilisateurs */
import express from 'express';

/** Récupère un utilisateur */
export async function fetchUser(id: number, includeMeta?: boolean): Promise<User> {
  // Vérifier identifiant
  return null as any;
}

export const formatTag = (name: string): string => name.trim();

export class UserRepo extends BaseRepo {
  private table: string = 'users';
  async findById(id: number): Promise<void> {}
}

app.get('/api/users/:id', fetchUser);
'''
    res = analyze_js_ts_source(ts_code, "src/users.ts")
    assert res["status"] == "success"
    assert res["language"] == "TypeScript"
    assert "express" in res["imports"]
    fn_names = [f["name"] for f in res["functions"]]
    assert "fetchUser" in fn_names
    assert "formatTag" in fn_names
    assert len(res["classes"]) == 1
    assert res["classes"][0]["name"] == "UserRepo"
    assert "BaseRepo" in res["classes"][0]["bases"]
    assert res["classes"][0]["methods"][0]["name"] == "findById"
    assert any("Vérifier identifiant" in c["text"] for c in res["comments"])

    eps = extract_js_ts_endpoints(ts_code, "src/users.ts")
    assert len(eps) == 1
    assert eps[0]["method"] == "GET"
    assert eps[0]["path"] == "/api/users/:id"
    assert eps[0]["path_parameters"] == ["id"]


def test_mixed_python_and_js_project_pipeline(tmp_path: Path) -> None:
    """Vérifie scan + AST Python + tree-sitter JS/TS + endpoints + modules.md."""
    (tmp_path / "app.py").write_text("# Main API\ndef health() -> str:\n    return 'ok'\n", encoding="utf-8")
    (tmp_path / "server.js").write_text(
        "// Express server\nconst express = require('express');\nfunction ping(req, res) { return res; }\napp.post('/ping', ping);\n",
        encoding="utf-8",
    )

    scan = scan_project(tmp_path)
    assert scan["python_files_count"] == 1
    assert scan["js_ts_files_count"] == 1

    extracted = extract_project_code(tmp_path, scan["python_files"], js_ts_files=scan["js_ts_files"])
    assert extracted["modules_analyzed"] == 2
    assert extracted["total_functions"] == 2
    assert extracted["total_comments"] >= 2

    endpoints = detect_project_endpoints(tmp_path, scan["python_files"], js_ts_files=scan["js_ts_files"])
    assert endpoints["total_endpoints"] == 1
    assert endpoints["endpoints"][0]["method"] == "POST"

    md = generate_modules_markdown(extracted)
    assert "(Python)" in md
    assert "(JavaScript)" in md
    assert "ping" in md
