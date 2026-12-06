"""Static analysis: functions, classes, signatures, docstrings, imports (Python + Tree-sitter languages)."""

from __future__ import annotations

from app.analyzers.engine import analyze_source

SRC = '''"""Pricing helpers."""
import math
from .models import Item


def total(items: list[Item], tax: float = 0.2) -> float:
    """Sum the item prices and add tax.

    Args:
        items: Items to sum.
        tax: Tax rate.

    Raises:
        ValueError: If tax is negative.
    """
    if tax < 0:
        raise ValueError("negative tax")
    return math.fsum(i.price for i in items) * (1 + tax)


async def fetch(url, *args, timeout=3, **kwargs):
    return None


class Cart:
    """A shopping cart."""

    currency: str = "EUR"

    def __init__(self, owner: str) -> None:
        self.owner = owner
        self.items: list[Item] = []

    def add(self, item: Item) -> None:
        self.items.append(item)

    def _secret(self):
        pass
'''


def test_module_level():
    m = analyze_source(SRC, "shop/pricing.py", "python")
    assert m.parse_error is None
    assert m.docstring == "Pricing helpers."
    assert m.module_name == "shop.pricing"
    assert len(m.imports) == 2
    assert any(i.is_relative for i in m.imports)


def test_function_signature_and_docstring():
    m = analyze_source(SRC, "pricing.py", "python")
    fn = next(f for f in m.functions if f.name == "total")
    assert [p.name for p in fn.params] == ["items", "tax"]
    assert fn.params[0].type == "list[Item]"
    assert fn.params[1].default == "0.2"
    assert fn.returns == "float"
    assert fn.raises == ["ValueError"]
    assert fn.docstring.startswith("Sum the item prices")
    assert fn.signature.startswith("def total(")


def test_async_and_varargs():
    m = analyze_source(SRC, "pricing.py", "python")
    fn = next(f for f in m.functions if f.name == "fetch")
    assert fn.is_async
    kinds = {p.name: p.kind for p in fn.params}
    assert kinds["args"] == "varargs" and kinds["kwargs"] == "kwargs"


def test_class_methods_and_attributes():
    m = analyze_source(SRC, "pricing.py", "python")
    cls = m.classes[0]
    assert cls.name == "Cart" and cls.docstring == "A shopping cart."
    assert [x.name for x in cls.methods] == ["__init__", "add", "_secret"]
    assert all(x.is_method for x in cls.methods)
    assert "self" not in [p.name for p in cls.methods[1].params]
    attrs = {a.name: a.type for a in cls.attributes}
    assert attrs["currency"] == "str" and attrs["owner"] == "str" and attrs["items"] == "list[Item]"
    assert cls.methods[2].visibility != "public"


def test_syntax_error_is_reported_not_raised():
    m = analyze_source("def broken(:\n  pass\n", "bad.py", "python")
    assert m.parse_error


def test_javascript_typescript_java():
    js = analyze_source("/** Adds. @param {number} a first */\nexport function add(a, b = 1) { return a + b; }\nclass A { run() {} }\n", "a.js", "javascript")
    assert js.functions[0].name == "add" and [p.name for p in js.functions[0].params] == ["a", "b"]
    assert js.classes[0].methods[0].name == "run"
    ts = analyze_source("export const mul = (a: number, b: number): number => a * b;\n", "m.ts", "typescript")
    assert ts.functions[0].name == "mul" and ts.functions[0].returns == "number"
    java = analyze_source(
        "package x;\npublic class C {\n  /** Says hi. */\n  public String hi(String name) throws IllegalStateException { return name; }\n}\n",
        "C.java", "java")
    m = java.classes[0].methods[0]
    assert m.name == "hi" and m.returns == "String" and m.raises == ["IllegalStateException"]


def test_project_analysis(shop_analysis):
    s = shop_analysis["summary"]
    assert s["languages"] == {"python": s["source_files"]}
    assert any(m["path"] == "app/services/pricing.py" for m in shop_analysis["modules"])
    edges = shop_analysis["dependencies"]["internal_edges"]
    assert any(e["target"].endswith("services/pricing.py") for e in edges)
    assert 0 <= shop_analysis["coverage"]["score"] <= 100


def test_analysis_api(client, shop_project):
    pid = shop_project["id"]
    assert client.get(f"/api/projects/{pid}/tree").json()["type"] == "dir"
    mods = client.get(f"/api/projects/{pid}/modules").json()
    assert any(m["functions"] for m in mods)
    arch = client.get(f"/api/projects/{pid}/architecture").json()
    assert arch["nodes"] and "graph" in arch["mermaid"]
