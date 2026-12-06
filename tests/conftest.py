"""Test configuration: isolated data directory and database for the whole session."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
_TMP = Path(tempfile.mkdtemp(prefix="docuagent_tests_"))
os.environ["DATA_DIR"] = str(_TMP / "data")
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"  # nothing listens there: tests never depend on a real Ollama
for p in (str(ROOT / "backend"), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


def zip_folder(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for path in folder.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                zf.write(path, str(path.relative_to(folder.parent)))
    return buf.getvalue()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def shop_project(client):
    r = client.post("/api/projects/upload", files={"file": ("shop_api.zip", zip_folder(FIXTURES / "shop_api"), "application/zip")})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture(scope="session")
def shop_analysis():
    from app.analyzers.engine import CodeAnalyzer

    return CodeAnalyzer().analyze(FIXTURES / "shop_api")


@pytest.fixture(scope="session")
def polyglot_analysis():
    from app.analyzers.engine import CodeAnalyzer

    return CodeAnalyzer().analyze(FIXTURES / "polyglot")
