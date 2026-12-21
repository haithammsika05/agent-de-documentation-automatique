"""DocGen pipeline: AST features, docstring normalisation, cleaning, repo-level split, model and training loop."""

from __future__ import annotations

import copy
import json
from collections import Counter

import pytest

from training.docgen import ast_features as A
from training.docgen import docstrings as D
from training.docgen import metrics as M
from training.docgen import prepare as P
from training.docgen.sources import repo_group

CFG = P.load_config()
PP = {**CFG["preprocessing"], "licenses": {}}


# ------------------------------------------------------------------ AST features

def test_strip_docstrings_removes_all_docstrings_and_keeps_code():
    code = 'class A:\n    """Class doc."""\n    def f(self, x):\n        """Method doc."""\n        # keep me\n        return x\n'
    out = A.strip_docstrings(code)
    assert "Class doc" not in out and "Method doc" not in out
    assert "# keep me" in out and "return x" in out
    compile(out, "<t>", "exec")


def test_strip_docstring_only_body_becomes_pass():
    out = A.strip_docstrings('def f():\n    """Only a docstring."""\n')
    assert "Only a docstring" not in out
    compile(out, "<t>", "exec")


def test_normalize_fixes_method_extracted_without_first_line_indent():
    code = "def f(\n        self,\n        a,\n    ):\n        x = a\n        return x"
    assert A.normalize_code(code) == "def f(\n    self,\n    a,\n):\n    x = a\n    return x"


def test_analyze_function_metadata_and_flat_ast():
    code = "@cache\ndef load(path: str, mode='r') -> bytes:\n    if not path:\n        raise ValueError('empty')\n    return open(path, mode).read()"
    meta = A.analyze(code)
    assert meta["kind"] == "function"
    assert meta["signature"] == "def load(path: str, mode='r') -> bytes"
    assert [p["name"] for p in meta["params"]] == ["path", "mode"]
    assert meta["raises"] == ["ValueError"] and meta["returns_value"] and meta["decorators"] == ["cache"]
    for tok in ("FunctionDef", "name:load", "arg:path", "If", "raise:ValueError", "Return", "return:yes"):
        assert tok in meta["ast_flat"].split()


def test_analyze_method_and_class():
    assert A.analyze("def f(self, a):\n    return a")["kind"] == "method"
    meta = A.analyze("class C(Base):\n    def __init__(self, n):\n        self.n = n\n    def run(self):\n        pass")
    assert meta["kind"] == "class" and meta["bases"] == ["Base"] and meta["methods"] == ["__init__", "run"]
    assert [p["name"] for p in meta["params"]] == ["n"]
    assert "def:run" in meta["ast_flat"]


def test_canonical_hash_ignores_formatting_and_comments():
    a = "def f(a,b):\n    return a+b"
    b = "def f(a, b):  # add\n\n    return (a + b)"
    assert A.canonical_hash(a) == A.canonical_hash(b)
    assert A.canonical_hash(a) != A.canonical_hash("def f(a, b):\n    return a - b")


def test_build_input_contains_structure_then_code():
    meta = A.analyze("def f(a):\n    return a")
    text = A.build_input(meta, "def f(a):\n    return a")
    assert text.index("<sig>") < text.index("<ast>") < text.index("<code>")
    assert A.build_input(meta, "x", use_ast=False) == "<code> x"


# ------------------------------------------------------------------ docstrings

def test_parse_flattened_google_docstring_from_ast_corpus():
    doc = ("Return an iterator over module parameters. Args: prefix (str): prefix to prepend. recurse (bool): if True, "
           "yields recursively. Yields: (str, Parameter): Tuple containing the name Example:: >>> for n in x: pass")
    p = D.parse_docstring(doc, ["prefix", "recurse"])
    assert p["style"] == "google"
    assert [(x["name"], x["type"]) for x in p["params"]] == [("prefix", "str"), ("recurse", "bool")]
    assert p["returns"].startswith("(str, Parameter): Tuple") and ">>>" not in D.render_target(p)


def test_parse_flattened_numpy_docstring():
    doc = ("Create a Hilbert matrix of order n. Parameters ---------- n : int The size of the array to create. "
           "Returns ------- h : (n, n) ndarray The Hilbert matrix. See Also -------- invhilbert : Compute the inverse.")
    p = D.parse_docstring(doc, ["n"])
    assert p["style"] == "numpy" and p["params"] == [{"name": "n", "type": "int", "desc": "The size of the array to create."}]
    assert p["returns"] == "(n, n) ndarray: The Hilbert matrix."
    assert "invhilbert" not in D.render_target(p)


def test_parse_multiline_sphinx_and_raises():
    doc = "Open a file.\n\n:param str path: the path\n:returns: a handle\n:raises IOError: if missing\n"
    p = D.parse_docstring(doc, ["path"])
    assert D.render_target(p) == ("Open a file.\nArgs:\n    path (str): the path\nReturns:\n    a handle\n"
                                  "Raises:\n    IOError: if missing")


def test_parse_google_multiline_raises_section():
    doc = "Divide a by b.\n\nArgs:\n    a: numerator\n    b: denominator\n\nRaises:\n    ZeroDivisionError: if b is 0\n"
    p = D.parse_docstring(doc, ["a", "b"])
    assert [x["name"] for x in p["params"]] == ["a", "b"]
    assert p["raises"] == [{"type": "ZeroDivisionError", "desc": "if b is 0"}]


@pytest.mark.parametrize("doc,issue", [
    ("Constructs the Hessian of sum of with respect to in . adds ops of with respect to .", "doc_stripped_references"),
    ("See https://example.com for the details of this", "doc_contains_url_or_html"),
    ("TODO", "placeholder_doc"),
    ("Getter.", "summary_too_short"),
    ("Возвращает сумму двух чисел и печатает её", "non_english"),
])
def test_quality_issues(doc, issue):
    assert issue in D.quality_issues(doc, D.parse_docstring(doc, []))


def test_good_docstring_has_no_issue():
    doc = "Return the sum of two numbers."
    assert D.quality_issues(doc, D.parse_docstring(doc, [])) == []


# ------------------------------------------------------------------ record processing

def raw(code, docstring=None, language="python", source="code2doc", repo="org/proj", sid="1", kind=None):
    return {"source": source, "source_id": sid, "repo": repo, "path": "m.py", "name": "f", "language": language,
            "code": code, "docstring": docstring, "kind_hint": kind, "original_split": "train", "extra": {}}


ADD = 'def add(a, b):\n        """Add two numbers.\n\n        Args:\n            a: first\n            b: second\n        """\n        return a + b'


def test_process_record_strips_docstring_from_input_no_leak():
    rec, status, h = P.process_record(raw(ADD), PP)
    assert status == "ok" and h
    assert "Add two numbers" not in rec["code"] and "Add two numbers" not in rec["input"]
    assert rec["target"] == "Add two numbers.\nArgs:\n    a: first\n    b: second"
    assert rec["repo_group"] == "proj" and rec["quality"]["n_params_documented"] == 2


def test_process_record_uses_dataset_docstring_when_code_has_none():
    rec, status, _ = P.process_record(raw("def add(a, b):\n    return a + b", "Add two numbers together.",
                                          source="ast_corpus", kind="function"), PP)
    assert status == "ok" and rec["target"] == "Add two numbers together."


@pytest.mark.parametrize("record,reason", [
    (raw("public int f() { return 1; }", "Return one.", language="java"), "excluded_incompatible_language"),
    (raw("def f(:\n  pass", "Broken code here."), "unparsable_code"),
    (raw("def f(a):\n    return a", None), "missing_docstring"),
    (raw("def f(a):\n    raise NotImplementedError", "Do something useful here."), "trivial_code"),
    (raw("x = 1", "Not a function at all."), "no_function_or_class"),
    (raw("def f(a):\n    return '\ud83d'", "Return a broken emoji string."), "invalid_unicode"),
    (raw('def f(a):\n    """Return the \\ud83d broken emoji."""\n    return a'), "invalid_unicode"),
])
def test_process_record_rejections(record, reason):
    assert P.process_record(record, PP)[1] == reason


# ------------------------------------------------------------------ split

def test_repo_group_normalisation_across_sources():
    assert repo_group("ast_corpus", "pandas") == repo_group("code2doc", "pandas-dev/pandas") == "pandas"
    assert repo_group("distilkaggle", "kaggle:123") == "kaggle:123"


def test_assign_splits_is_repo_disjoint_and_shared_across_sources():
    groups = {"ast_corpus": Counter({f"lib{i}": 100 + i for i in range(20)}),
              "codesearchnet": Counter({**{f"lib{i}": 5 for i in range(20)}, **{f"r{i}": 10 for i in range(300)}})}
    assign = P.assign_splits(groups, ["ast_corpus", "codesearchnet"], {"train": 0.8, "validation": 0.1, "test": 0.1}, 1)
    assert set(assign.values()) == {"train", "validation", "test"}
    for src, counts in groups.items():
        tot = sum(counts.values())
        share = {s: sum(n for g, n in counts.items() if assign[g] == s) / tot for s in P.SPLITS}
        assert 0.7 < share["train"] < 0.9 and share["test"] > 0.05, (src, share)
    assert assign == P.assign_splits(groups, ["ast_corpus", "codesearchnet"],
                                     {"train": 0.8, "validation": 0.1, "test": 0.1}, 1)


def _fake_sources(n_repos=12, per_repo=6):
    rows = []
    for r in range(n_repos):
        for i in range(per_repo):
            body = f"def f_{r}_{i}(value, scale=2):\n    \"\"\"Scale value number {i} of repo {r}.\n\n    Args:\n        value: the input value\n        scale: the factor\n\n    Returns:\n        the scaled value\n    \"\"\"\n    if value is None:\n        raise ValueError('value')\n    return value * scale + {i}"
            rows.append(raw(body, source="ast_corpus" if r % 2 else "codesearchnet", repo=f"org/repo{r}", sid=f"{r}-{i}"))
    rows.append(copy.deepcopy(rows[0]) | {"source_id": "dup"})  # exact duplicate
    rows.append(raw("public void x() {}", "Java code is excluded.", language="java", repo="org/j", sid="j"))
    return rows


def _run_prepare(tmp_path, monkeypatch):
    rows = _fake_sources()
    adapters = {s: (lambda c, s=s: iter([r for r in rows if r["source"] == s])) for s in ("ast_corpus", "codesearchnet")}
    adapters |= {"code2doc": lambda c: iter([r for r in rows if r["language"] == "java"]), "distilkaggle": lambda c: iter([])}
    monkeypatch.setattr(P, "ADAPTERS", adapters)
    cfg = copy.deepcopy(CFG)
    cfg["output"] = {"dir": str(tmp_path / "out"), "report_md": str(tmp_path / "report.md")}
    return cfg, rows, P.prepare(cfg, workers=1)


def test_prepare_end_to_end_writes_jsonl_and_report(tmp_path, monkeypatch):
    cfg, rows, rep = _run_prepare(tmp_path, monkeypatch)
    t = rep["totals"]
    assert t["original_examples"] == len(rows)
    assert t["duplicates"] == 1 and t["valid_examples"] == 12 * 6
    assert rep["sources"]["code2doc"]["removed_by_reason"] == {"excluded_incompatible_language": 1}
    assert all(v == 0 for v in t["repository_overlap_between_splits"].values())
    seen = {}
    for split in P.SPLITS:
        for line in (tmp_path / "out" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            assert rec["split"] == split and "Scale value" not in rec["input"]
            seen.setdefault(rec["repo_group"], set()).add(split)
    assert all(len(s) == 1 for s in seen.values())
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "Removed examples by reason" in md and "Licensing and provenance" in md


# ------------------------------------------------------------------ metrics

def test_structure_metrics():
    ref = "Add numbers.\nArgs:\n    a: x\n    b: y\nReturns:\n    sum"
    hyp = "Add two numbers.\nArgs:\n    a: x\n    c: z"
    s = M.structure([ref], [hyp], [["a", "b"]])
    assert s["param_name_recall"] == 50.0 and s["param_name_precision_vs_signature"] == 50.0
    assert s["section_f1"]["Args"] == 100.0 and s["section_f1"]["Returns"] == 0.0


# ------------------------------------------------------------------ model + training loop

def test_transformer_learns_toy_mapping():
    import torch

    from training.docgen.model import DocTransformer

    torch.manual_seed(0)
    model = DocTransformer(20, 0, d_model=32, nhead=2, encoder_layers=1, decoder_layers=1, dim_feedforward=64,
                           dropout=0.0, max_source_tokens=8, max_target_tokens=8)
    src = torch.tensor([[3, 4, 5, 2], [6, 7, 2, 0]])
    tgt = torch.tensor([[1, 9, 10, 2], [1, 11, 2, 0]])
    opt = torch.optim.Adam(model.parameters(), lr=0.01)
    for _ in range(150):
        logits = model(src, tgt[:, :-1])
        loss = torch.nn.functional.cross_entropy(logits.reshape(-1, 20), tgt[:, 1:].reshape(-1), ignore_index=0)
        opt.zero_grad()
        loss.backward()
        opt.step()
    assert float(loss) < 0.05
    assert model.greedy(src, 1, 2, 6)[0][:3] == [9, 10, 2]
    assert model.beam(src[:1], 1, 2, 6, beam_size=2)[:3] == [9, 10, 2]


def test_training_loop_saves_best_checkpoint_and_inference_works(tmp_path, monkeypatch):
    from training.docgen import train as T
    from training.docgen.inference import DocGenerator

    cfg, _, _ = _run_prepare(tmp_path, monkeypatch)
    monkeypatch.setattr(T, "STATUS", tmp_path / "status.json")
    t = cfg["training"]
    t.update(epochs=2, warmup_steps=2, batch_size=8, generation_eval_samples=4, runs_dir=str(tmp_path / "runs"),
             best_dir=str(tmp_path / "best"), write_reports=False, early_stopping_patience=5)
    cfg["model"].update(d_model=32, nhead=2, encoder_layers=1, decoder_layers=1, dim_feedforward=64,
                        max_source_tokens=96, max_target_tokens=40)
    cfg["tokenizer"].update(vocab_size=400, min_frequency=1)
    cfg["evaluation"]["max_new_tokens"] = 12
    summary = T.train(cfg, "t")
    assert summary["epochs_run"] == 2 and len(summary["history"]) == 2
    assert all(h["val_loss"] > 0 for h in summary["history"])
    lines = (tmp_path / "runs" / "t" / "loss_history.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("epoch,step,train_loss,val_loss") and len(lines) == 3
    assert DocGenerator.available(tmp_path / "best")
    gen = DocGenerator.load(tmp_path / "best", device="cpu")
    out = gen.document('def mul(x, y):\n    """Docstring is stripped before inference."""\n    return x * y')
    assert out["name"] == "mul" and isinstance(out["text"], str)


# ------------------------------------------------------------------ backend integration

def test_docgen_documenter_grounds_output_on_analysed_code(monkeypatch):
    from app.services import local_model_service as lms
    from app.services.llm_documenter import DocGenDocumenter

    class FakeGen:
        def document(self, code):
            return {"summary": "Divide a by b.", "args": "    a (int): numerator\n    zzz: invented",
                    "returns": "    the quotient", "raises": "    ZeroDivisionError: if b is 0\n    KeyError: never",
                    "latency_sec": 0.01}

    monkeypatch.setattr(lms, "get_docgen", lambda: FakeGen())
    fn = {"qualname": "div", "params": [{"name": "a"}, {"name": "b"}], "raises": ["ZeroDivisionError"]}
    d = DocGenDocumenter().describe_function(fn, "python", "def div(a, b):\n    return a / b")
    assert d.summary == "Divide a by b." and d.params == {"a": "numerator"} and d.returns == "the quotient"
    assert d.raises == {"ZeroDivisionError": "if b is 0"}
    assert "invented parameter 'zzz'" in d.rejected and any("KeyError" in r for r in d.rejected)
    assert DocGenDocumenter().describe_function(fn, "java", "x").summary is None


def test_exception_is_rejected_when_the_code_raises_nothing(monkeypatch):
    from app.services import local_model_service as lms
    from app.services.llm_documenter import DocGenDocumenter

    class FakeGen:
        def document(self, code):
            return {"summary": "Add.", "args": None, "returns": None, "raises": "    ValueError: never", "latency_sec": 0.01}

    monkeypatch.setattr(lms, "get_docgen", lambda: FakeGen())
    d = DocGenDocumenter().describe_function({"params": [], "raises": []}, "python", "def add():\n    return 1")
    assert d.raises == {} and d.rejected == ["exception 'ValueError' not raised in the code"]


def test_module_summary_lists_contents_without_calling_the_model(monkeypatch):
    from app.services import local_model_service as lms
    from app.services.llm_documenter import DocGenDocumenter

    monkeypatch.setattr(lms, "get_docgen", lambda: pytest.fail("the model must not describe a module"))
    doc = DocGenDocumenter()
    assert doc.describe_module("m.py", ["Order"], ["load", "save"]).summary == "Defines the class `Order` and the functions `load`, `save`."
    assert doc.describe_module("n.py", [], list("abcdefg")).summary == "Defines the functions `a`, `b`, `c`, `d`, `e` and 2 more."
    assert doc.describe_module("empty.py", [], []).summary is None
    assert [p for p, _ in doc.module_summaries] == ["m.py", "n.py"]


def test_repetition_guard_blocks_loops_but_not_the_args_layout(tmp_path):
    import torch

    from training.docgen.model import DocTransformer, repetition_guard, train_tokenizer

    tok = train_tokenizer(["Args:\n    a: The value.\n    b: The value."] * 5, 300, 1, tmp_path / "tok.json")
    guard = repetition_guard(tok)
    ids = tok.encode("Args:\n    a: The value.\n    b: The value.").ids
    assert all(ids[i] not in guard(ids[:i]) for i in range(len(ids)))  # same wording on two lines stays possible
    assert guard([]) == set() and 7 in guard([7])
    assert 9 in guard([7, 8, 9, 7, 8]) and 9 not in guard([7, 8, 9, 6, 8])

    torch.manual_seed(0)
    model = DocTransformer(tok.get_vocab_size(), 0, d_model=16, nhead=2, encoder_layers=1, decoder_layers=1,
                           dim_feedforward=16, dropout=0.0, max_source_tokens=8, max_target_tokens=30).eval()
    out = model.greedy(torch.tensor([[12, 13, 2]]), 1, 2, 30, guard=guard)[0]
    assert all(t not in guard(out[:i]) for i, t in enumerate(out))
