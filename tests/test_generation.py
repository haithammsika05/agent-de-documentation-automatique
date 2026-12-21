"""Markdown, README and OpenAPI generation (static mode), preview/apply and exports."""

from __future__ import annotations

import json

import yaml

from app.generators.markdown import has_valid_markdown_structure, parse_endpoint_doc, parse_function_doc, render_class_doc, render_endpoint_doc, render_function_doc
from app.generators.openapi import build_openapi, to_json, to_yaml, validate_openapi
from app.generators.readme import generate_readme, merge_readme


def test_function_markdown_is_grounded(shop_analysis):
    for m in shop_analysis["modules"]:
        for fn in m["functions"]:
            md = render_function_doc(fn, m["language"])
            assert has_valid_markdown_structure(md)
            parsed = parse_function_doc(md)
            assert parsed["name"] == fn["name"]
            assert [p["name"] for p in parsed["params"]] == [p["name"] for p in fn["params"]]


def test_unknown_facts_are_marked_not_invented():
    fn = {"name": "f", "qualname": "f", "signature": "def f(x)", "params": [{"name": "x", "type": None, "default": None, "kind": "positional"}],
          "returns": None, "docstring": None, "decorators": [], "raises": [], "is_async": False, "is_method": False, "returns_value": True,
          "start_line": 1, "end_line": 2, "visibility": "public"}
    md = render_function_doc(fn, "python")
    assert "unknown" in md
    assert parse_function_doc(md)["raises"] == []


def test_endpoint_markdown_round_trip(shop_analysis):
    for ep in shop_analysis["endpoints"]:
        parsed = parse_endpoint_doc(render_endpoint_doc(ep))
        assert (parsed["method"], parsed["path"]) == (ep["method"], ep["path"])
        assert sorted(parsed["statuses"]) == sorted(r["status"] for r in ep["responses"])


def test_openapi_is_valid_json_and_yaml(shop_analysis):
    spec, _ = build_openapi("shop", shop_analysis["endpoints"], shop_analysis["modules"])
    assert validate_openapi(spec) == []
    assert spec["openapi"].startswith("3.")
    assert set(spec["paths"]) == {e["path"] for e in shop_analysis["endpoints"]}
    assert json.loads(to_json(spec)) == spec
    assert yaml.safe_load(to_yaml(spec)) == spec


def test_readme_generation_and_merge(shop_analysis):
    md = generate_readme(shop_analysis)
    assert has_valid_markdown_structure(md)
    for e in shop_analysis["endpoints"]:
        assert f"`{e['path']}`" in md
    merged = merge_readme("# My project\n\nHand-written intro.\n", md)
    assert "Hand-written intro." in merged and "docuagent:start" in merged
    assert merge_readme(merged, md).count("docuagent:start") == 1


def test_generate_preview_apply_with_backup(client, shop_project):
    pid = shop_project["id"]
    r = client.post(f"/api/projects/{pid}/docs/generate", json={"mode": "static"})
    assert r.status_code == 200
    kinds = {d["kind"]: d["valid"] for d in r.json()["documents"]}
    assert set(kinds) == {"readme", "modules", "functions", "classes", "api", "openapi_json", "openapi_yaml", "architecture"}
    assert all(kinds.values())
    preview = client.post(f"/api/projects/{pid}/docs/preview", json={"kinds": ["readme"]}).json()
    assert preview[0]["exists"] and preview[0]["diff"]
    applied = client.post(f"/api/projects/{pid}/docs/apply", json={"kinds": ["readme", "functions"]}).json()
    assert applied["written"] == ["README.md"]
    assert applied["refused"][0]["kind"] == "functions"
    assert applied["backup"]


def test_exports(client, shop_project):
    pid = shop_project["id"]
    client.post(f"/api/projects/{pid}/docs/generate", json={"mode": "static"})
    z = client.get(f"/api/projects/{pid}/docs-export")
    assert z.status_code == 200 and z.content[:2] == b"PK"
    d = client.get(f"/api/projects/{pid}/docs/openapi_yaml/download")
    assert d.status_code == 200 and "openapi.yaml" in d.headers["content-disposition"]
    assert yaml.safe_load(d.text)["openapi"].startswith("3.")


def test_author_docstring_wins_over_model_text():
    fn = {"name": "f", "signature": "def f(x, y)", "params": [{"name": "x"}, {"name": "y"}], "returns": "int",
          "raises": ["ValueError"], "docstring": "Human summary.\n\nArgs:\n    x: human x\n"}
    md = render_function_doc(fn, "python", summary="Model summary.", param_descriptions={"x": "model x", "y": "model y"},
                             return_description="model return", raise_descriptions={"ValueError": "model raise"})
    assert "Human summary." in md and "human x" in md and "Model summary." not in md and "model x" not in md
    assert all(t in md for t in ("model y", "model return", "model raise"))  # gaps are still filled
    cls = {"name": "C", "docstring": "Human class.", "methods": [{"name": "m", "signature": "def m()", "docstring": "Human method."},
                                                                  {"name": "n", "signature": "def n()"}]}
    md = render_class_doc(cls, "python", summary="Model class.", method_summaries={"m": "Model m.", "n": "Model n."})
    assert "Human class." in md and "Human method." in md and "Model n." in md
    assert "Model class." not in md and "Model m." not in md
