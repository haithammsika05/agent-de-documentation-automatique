"""ZIP import and secure extraction; imported code is never executed."""

from __future__ import annotations

import io
import stat
import zipfile

import pytest

from app.core.security import UnsafeArchiveError, safe_extract_zip, strip_single_root


def make_zip(tmp_path, entries: dict[str, bytes], symlink: str | None = None):
    path = tmp_path / "a.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")
    return path


def test_extracts_normal_archive(tmp_path):
    z = make_zip(tmp_path, {"proj/app.py": b"print('x')\n", "proj/pkg/mod.py": b"x = 1\n"})
    files = safe_extract_zip(z, tmp_path / "out")
    assert sorted(files) == ["proj/app.py", "proj/pkg/mod.py"]
    assert strip_single_root(tmp_path / "out").name == "proj"


@pytest.mark.parametrize("name", ["../evil.py", "a/../../evil.py", "/abs/evil.py", "C:/evil.py"])
def test_rejects_path_traversal_and_absolute(tmp_path, name):
    z = make_zip(tmp_path, {name: b"x"})
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(z, tmp_path / "out")
    assert not (tmp_path / "evil.py").exists()


def test_rejects_symlink(tmp_path):
    z = make_zip(tmp_path, {"ok.py": b"x"}, symlink="link")
    with pytest.raises(UnsafeArchiveError, match="Symbolic link"):
        safe_extract_zip(z, tmp_path / "out")


def test_rejects_zip_bomb_ratio(tmp_path):
    z = make_zip(tmp_path, {"bomb.txt": b"0" * 20_000_000})
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(z, tmp_path / "out")


def test_rejects_corrupt_archive(tmp_path):
    p = tmp_path / "bad.zip"
    p.write_bytes(b"not a zip")
    with pytest.raises(UnsafeArchiveError):
        safe_extract_zip(p, tmp_path / "out")


def test_upload_endpoint_rejects_non_zip(client):
    r = client.post("/api/projects/upload", files={"file": ("x.tar", b"abc", "application/x-tar")})
    assert r.status_code == 400


def test_upload_endpoint_rejects_traversal(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../escape.py", "x = 1")
    r = client.post("/api/projects/upload", files={"file": ("evil.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 400
    assert "traversal" in r.json()["detail"].lower()


def test_upload_and_analyse(shop_project):
    s = shop_project["summary"]
    assert shop_project["status"] == "analyzed"
    assert s["endpoints"] == 6 and s["functions"] > 0 and s["classes"] > 0


def test_imported_code_is_never_executed(client, tmp_path):
    marker = tmp_path / "executed.txt"
    code = f"open(r'{marker}', 'w').write('ran')\n"
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in ("p/main.py", "p/setup.py", "p/conftest.py", "p/__init__.py"):
            zf.writestr(name, code)
    r = client.post("/api/projects/upload", files={"file": ("p.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.post(f"/api/projects/{pid}/docs/generate", json={"mode": "static"}).status_code == 200
    assert not marker.exists()


def test_project_lifecycle(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("tmp/app.py", "def f():\n    return 1\n")
    pid = client.post("/api/projects/upload", files={"file": ("tmp.zip", buf.getvalue(), "application/zip")}).json()["id"]
    assert client.get(f"/api/projects/{pid}/file", params={"path": "app.py"}).json()["content"].startswith("def f")
    assert client.get(f"/api/projects/{pid}/file", params={"path": "../../secret"}).status_code in (400, 404)
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404
