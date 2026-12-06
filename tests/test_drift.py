"""Drift detection between code (static analysis = truth) and documentation."""

from __future__ import annotations

from app.services.drift_detector import (
    detect_endpoint_doc_drift,
    detect_function_drift,
    detect_readme_references,
    detect_snapshot_changes,
    norm_path,
    run_drift_detection,
)


def fn(name="f", params=(("x", "int"),), returns="int", doc=None, returns_value=True):
    return {"name": name, "qualname": name, "signature": f"def {name}(...)",
            "params": [{"name": n, "type": t, "default": None, "kind": "positional"} for n, t in params],
            "returns": returns, "docstring": doc, "raises": [], "is_method": False, "returns_value": returns_value,
            "start_line": 3, "visibility": "public"}


def types(issues):
    return sorted(i["type"] for i in issues)


def test_undocumented_function_gets_suggestion():
    [issue] = detect_function_drift(fn(), "python")
    assert issue["type"] == "undocumented_function"
    assert "Args:" in issue["suggestion"] and "x (int)" in issue["suggestion"]


def test_consistent_docstring_has_no_drift():
    doc = "Double x.\n\nArgs:\n    x (int): Value.\n\nReturns:\n    int: Twice x."
    assert detect_function_drift(fn(doc=doc), "python") == []


def test_obsolete_and_missing_parameters():
    doc = "Do it.\n\nArgs:\n    old (int): Removed.\n"
    t = types(detect_function_drift(fn(doc=doc), "python"))
    assert t == ["missing_parameter", "obsolete_parameter"]


def test_type_and_return_mismatch():
    doc = "Do it.\n\nArgs:\n    x (str): Value.\n\nReturns:\n    str: Text."
    t = types(detect_function_drift(fn(doc=doc), "python"))
    assert t == ["return_mismatch", "type_mismatch"]


def test_documented_return_but_none_returned():
    doc = "Do it.\n\nArgs:\n    x (int): Value.\n\nReturns:\n    Something."
    issues = detect_function_drift(fn(doc=doc, returns=None, returns_value=False), "python")
    assert types(issues) == ["return_mismatch"]


def test_private_functions_ignored():
    f = fn(name="_hidden")
    f["visibility"] = "private"
    assert detect_function_drift(f, "python") == []


def test_norm_path_unifies_param_syntaxes():
    assert norm_path("/users/{id}") == norm_path("/users/:id") == norm_path("/users/<int:id>/") == "/users/{}"


ENDPOINTS = [
    {"method": "GET", "path": "/items/{id}", "file": "a.py", "line": 1, "handler": "get_item"},
    {"method": "POST", "path": "/items", "file": "a.py", "line": 5, "handler": "create"},
]


def test_readme_endpoint_drift():
    readme = "## API\n- `GET /items/{item_id}`\n- `DELETE /items/{id}`\n- `GET /legacy`\n"
    t = types(detect_endpoint_doc_drift(ENDPOINTS, readme, "README.md"))
    assert t == ["http_method_mismatch", "missing_endpoint", "removed_endpoint"]


def test_openapi_endpoint_drift():
    spec = '{"openapi": "3.1.0", "paths": {"/items/{id}": {"get": {}}, "/gone": {"post": {}}}}'
    t = types(detect_endpoint_doc_drift(ENDPOINTS, spec, "openapi.json", "openapi"))
    assert t == ["missing_endpoint", "removed_endpoint"]


def test_readme_references_to_missing_files_and_symbols():
    analysis = {"files": [{"path": "app/main.py"}], "modules": [{"functions": [{"name": "run"}], "classes": []}]}
    issues = detect_readme_references("See `main.py`, `old.py`, `run()` and `vanished()`.", analysis, "README.md")
    assert sorted(i["element"] for i in issues) == ["old.py", "vanished()"]


def test_snapshot_changes_detect_signature_and_deleted_endpoint():
    def analysis(params, endpoints):
        f = fn(params=params)
        return {"modules": [{"path": "m.py", "functions": [f], "classes": []}], "endpoints": endpoints}

    prev = analysis((("x", "int"),), ENDPOINTS)
    cur = analysis((("x", "int"), ("y", "str")), ENDPOINTS[:1])
    t = types(detect_snapshot_changes(prev, cur))
    assert t == ["endpoint_deleted", "parameter_changed"]
    assert detect_snapshot_changes(None, cur) == []


def test_run_drift_detection_scores(shop_analysis):
    report = run_drift_detection(shop_analysis)
    assert 0 <= report["score"] <= 100
    assert report["total"] == len(report["issues"])
    assert all(i["id"] == n for n, i in enumerate(report["issues"], 1))


def test_drift_api(client, shop_project):
    pid = shop_project["id"]
    latest = client.get(f"/api/projects/{pid}/drift").json()
    assert "score" in latest and isinstance(latest["issues"], list)
    run = client.post(f"/api/projects/{pid}/drift/run").json()
    assert run["trigger"] == "manual"
    assert len(client.get(f"/api/projects/{pid}/drift/history").json()) >= 2
    proposals = client.post(f"/api/projects/{pid}/drift/propose").json()
    assert isinstance(proposals, list) and proposals
