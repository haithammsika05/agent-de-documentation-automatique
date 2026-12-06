"""REST endpoint detection across frameworks."""

from __future__ import annotations


def eps(analysis):
    return {(e["method"], e["path"]): e for e in analysis["endpoints"]}


def test_fastapi_endpoints(shop_analysis):
    e = eps(shop_analysis)
    assert ("GET", "/health") in e and ("POST", "/orders") in e
    assert len(e) == 6
    assert {x["framework"] for x in e.values()} == {"FastAPI"}
    with_id = [x for x in e.values() if "{" in x["path"]]
    assert with_id and all(x["path_params"] for x in with_id)


def test_polyglot_frameworks(polyglot_analysis):
    fw = {e["framework"] for e in polyglot_analysis["endpoints"]}
    assert {"Flask", "Express", "Spring Boot"} <= fw
    assert any("Django" in f for f in fw)
    assert len(polyglot_analysis["endpoints"]) == 14


def test_flask_converters(polyglot_analysis):
    flask = [e for e in polyglot_analysis["endpoints"] if e["framework"] == "Flask"]
    assert any("{" in e["path"] for e in flask)
    assert all("<" not in e["path"] for e in flask)


def test_spring_annotations(polyglot_analysis):
    spring = [e for e in polyglot_analysis["endpoints"] if e["framework"] == "Spring Boot"]
    assert {e["method"] for e in spring} >= {"GET", "POST"}
    assert any(e["path_params"] for e in spring)


def test_inline_fastapi_detection():
    from app.analyzers.engine import analyze_source, endpoints_for_sources

    src = (
        "from fastapi import APIRouter, HTTPException\n"
        "router = APIRouter(prefix='/items')\n\n"
        "@router.get('/{item_id}')\n"
        "def read(item_id: int, q: str | None = None):\n"
        "    if item_id < 0:\n"
        "        raise HTTPException(status_code=404, detail='nope')\n"
        "    return {}\n"
    )
    m = analyze_source(src, "items.py", "python")
    [ep] = endpoints_for_sources([m], {"items.py": src})
    assert ep.method == "GET" and ep.path == "/items/{item_id}"
    assert [p.name for p in ep.path_params] == ["item_id"]
    assert [p.name for p in ep.query_params] == ["q"]
    assert {"200", "404", "422"} <= {r.status for r in ep.responses}


def test_endpoints_api(client, shop_project):
    pid = shop_project["id"]
    assert len(client.get(f"/api/projects/{pid}/endpoints").json()) == 6
    oas = client.get(f"/api/projects/{pid}/openapi").json()
    assert oas["valid"] and oas["errors"] == []
