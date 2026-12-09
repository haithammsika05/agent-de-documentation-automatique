"""LocalDocumenter: the (fine-tuned) local model only writes descriptions; facts stay from static analysis."""

from __future__ import annotations

from app.services import local_model_service
from app.services.llm_documenter import LocalDocumenter


class FakeSummarizer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bool]] = []

    def generate(self, code, use_adapter=True, instruction=None, max_new_tokens=None):
        self.calls.append((code, use_adapter))
        return f"Describes {code.split('(')[0].split()[-1]}.", 0.01


def test_function_description_uses_adapter_and_strips_docstring(monkeypatch):
    fake = FakeSummarizer()
    monkeypatch.setattr(local_model_service, "get_summarizer", lambda finetuned: (fake, finetuned))
    d = LocalDocumenter(finetuned=True).describe_function(
        {"qualname": "add", "params": []}, "python", '    def add(a, b):\n        """Add."""\n        return a + b')
    assert d.summary == "Describes add." and d.error is None and d.params == {}
    code, used_adapter = fake.calls[0]
    assert used_adapter is True and '"""' not in code and code.startswith("def add")


def test_base_mode_disables_adapter_and_non_python_is_skipped(monkeypatch):
    fake = FakeSummarizer()
    monkeypatch.setattr(local_model_service, "get_summarizer", lambda finetuned: (fake, finetuned))
    doc = LocalDocumenter(finetuned=False)
    doc.describe_function({"qualname": "f"}, "python", "def f():\n    return 1")
    assert fake.calls[-1][1] is False
    assert doc.describe_function({"qualname": "f"}, "java", "int f() { return 1; }").summary is None


def test_project_description_composed_from_module_summaries(monkeypatch):
    fake = FakeSummarizer()
    monkeypatch.setattr(local_model_service, "get_summarizer", lambda finetuned: (fake, finetuned))
    doc = LocalDocumenter(finetuned=True)
    assert doc.describe_text("software project", {}).summary is None  # nothing invented
    doc.describe_text("module", {"path": "app/pricing.py"}, "def price(x):\n    return x")
    project = doc.describe_text("software project", {"name": "shop"})
    assert "app/pricing.py" in project.summary and "Describes price." in project.summary


def test_missing_model_falls_back_with_error(monkeypatch):
    def boom(finetuned):
        raise local_model_service.LocalModelUnavailable("no adapter")

    monkeypatch.setattr(local_model_service, "get_summarizer", boom)
    d = LocalDocumenter(finetuned=True).describe_function({"qualname": "f"}, "python", "def f():\n    return 1")
    assert d.summary is None and "no adapter" in d.error
