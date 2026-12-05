"""Tests unitaires pour les exportateurs HTML/PDF/Markdown et le rendu Streamlit."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from frontend.components.exporters import (  # noqa: E402
    build_combined_markdown,
    export_documentation_html,
    export_documentation_pdf,
)


def test_exporters_markdown_html_and_pdf() -> None:
    """Vérifie la génération des exports Markdown, HTML et PDF valides."""
    md = build_combined_markdown(
        "DemoProj",
        "# DemoProj\nPrésentation.",
        "## Module `app.py`\n- `run()`",
        "# Architecture\n```mermaid\nflowchart TD\nA-->B\n```",
        "openapi: 3.0.3\ninfo:\n  title: Demo\n  version: 1.0.0\npaths: {}",
    )
    assert "# Documentation Complète — DemoProj" in md

    html_bytes = export_documentation_html("DemoProj", "# DemoProj", "## Module", "# Arch", "openapi: 3.0.3")
    html_str = html_bytes.decode("utf-8")
    assert "<!DOCTYPE html>" in html_str
    assert "DemoProj" in html_str

    pdf_bytes = export_documentation_pdf("DemoProj", "# DemoProj", "## Module", "# Arch", "openapi: 3.0.3")
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_bytes


def test_all_streamlit_pages_render_without_exception() -> None:
    """Vérifie que toutes les pages Streamlit se chargent sans exception."""
    st_testing = pytest.importorskip("streamlit.testing.v1")
    AppTest = st_testing.AppTest

    pages = [ROOT_DIR / "frontend" / "app.py"] + sorted(
        (ROOT_DIR / "frontend" / "pages").glob("*.py")
    )
    for page in pages:
        at = AppTest.from_file(str(page), default_timeout=15)
        if page.name == "4_Documentation.py":
            at.session_state["current_project_id"] = "demo123"
            at.session_state["imported_projects"] = {"demo123": {"project_name": "Demo"}}
            at.session_state["documentation_cache"] = {
                "demo123": {
                    "content": {
                        "readme": "# Demo\nAprès",
                        "readme_before": "# Demo\nAvant",
                        "readme_diff": "--- before\n+++ after\n-Avant\n+Après",
                        "modules": "## Module `app.py`\n- `run()`",
                        "openapi_yaml": "openapi: 3.0.3\ninfo:\n  title: Demo\n  version: 1.0.0\npaths: {}",
                        "openapi_json": json.dumps(
                            {
                                "openapi": "3.0.3",
                                "info": {"title": "Demo", "version": "1.0.0"},
                                "paths": {"/health": {"get": {"summary": "health", "responses": {"200": {"description": "OK"}}}}},
                            }
                        ),
                        "architecture": "# Arch\n```mermaid\nflowchart TD\nA-->B\n```",
                    }
                }
            }
        at.run()
        assert not at.exception, f"Exception dans {page.name}: {at.exception}"
