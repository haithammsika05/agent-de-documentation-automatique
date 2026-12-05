"""Tests unitaires du pipeline Dataset (repos.yaml, nettoyage minifié/PII, filtre qualité SFT)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from dataset.scripts.clean_data import (  # noqa: E402
    clean_dataset_records,
    is_minified_code,
    sanitize_pii,
)
from dataset.scripts.collect_data import add_strict_mode_param_ast, load_repo_specs  # noqa: E402
from dataset.scripts.generate_instruction_pairs import (  # noqa: E402
    generate_sft_dataset,
    quality_filter_pair,
    verify_cited_symbols_in_code,
)


def test_repos_yaml_valid_and_licensed() -> None:
    """Vérifie le chargement de `dataset/repos.yaml` avec licences permissives."""
    specs = load_repo_specs(ROOT_DIR / "dataset" / "repos.yaml")
    assert len(specs) >= 15
    assert all(s["license"] in {"MIT", "BSD-3-Clause", "Apache-2.0", "BSD-2-Clause"} for s in specs)


def test_clean_data_minified_and_pii_redaction() -> None:
    """Vérifie le rejet du code minifié et le masquage des PII/secrets."""
    minified = "var a=1;var b=2;var c=3;var d=4;var e=5;var f=6;var g=7;var h=8;var i=9;" + ("x=1;" * 120)
    assert is_minified_code(minified, "bundle.js") is True
    assert is_minified_code("def ok():\n    return 1\n", "ok.py") is False

    masked, hits = sanitize_pii("Contact john.doe@example.com from 192.168.10.22")
    assert hits == 2
    assert "[EMAIL_REDACTED]" in masked
    assert "[IP_REDACTED]" in masked

    rows = [
        {
            "id": "d1_min",
            "repo": "x/y",
            "commit": "abc",
            "license": "MIT",
            "language": "javascript",
            "file_path": "app.min.js",
            "symbol": "fn",
            "code": minified,
            "signature": "fn()",
            "reference_doc": "Some documentation text long enough.",
            "split": "train",
        },
        {
            "id": "d1_ok",
            "repo": "x/y",
            "commit": "abc",
            "license": "MIT",
            "language": "python",
            "file_path": "mod.py",
            "symbol": "fn",
            "code": "def fn(x: int) -> int:\n    # admin@corp.org\n    return x\n",
            "signature": "def fn(x: int) -> int",
            "reference_doc": "Returns x cleanly.",
            "split": "train",
        },
    ]
    cleaned, report = clean_dataset_records("D1", rows)
    assert report["dropped_minified"] == 1
    assert report["pii_redacted"] >= 1
    assert len(cleaned) == 1
    assert "[EMAIL_REDACTED]" in cleaned[0]["code"]


def test_quality_filter_openapi_and_cited_symbols() -> None:
    """Vérifie le filtre qualité SFT (OpenAPI valide + symboles cités existants)."""
    bad_api = {
        "task_type": "api_documentation",
        "instruction": "Génère une spec OpenAPI.",
        "input": "GET /items",
        "output": json.dumps({"openapi": "2.0", "paths": {}}),
    }
    ok_bad, _ = quality_filter_pair(bad_api)
    assert ok_bad is False

    assert verify_cited_symbols_in_code("Appelle `real_fn`.", "def real_fn(): pass", {"real_fn"}) is True
    assert verify_cited_symbols_in_code("Appelle `hallucinated_fn`.", "def real_fn(): pass", {"real_fn"}) is False


def test_add_strict_mode_keeps_valid_python_syntax() -> None:
    """Vérifie que `add_strict_mode_param_ast` produit une syntaxe Python valide même avec `self`."""
    import ast

    src = "def make_signer(self, salt: str | None = None):\n    return salt\n"
    mutated = add_strict_mode_param_ast(src)
    assert "strict_mode" in mutated
    ast.parse(mutated)


def test_sft_generation_outputs_zero_leakage(tmp_path: Path) -> None:
    """Vérifie l'export train/validation/test SFT avec zéro fuite entre projets."""
    # Copier uniquement un sous-ensemble minimal pour un test rapide isolé
    import shutil

    ds = tmp_path / "dataset"
    shutil.copytree(ROOT_DIR / "dataset", ds)
    summary = generate_sft_dataset(dataset_dir=ds, use_ollama=False)
    assert summary["total_kept"] > 250
    assert summary["leakage"] == {"train_validation": [], "train_test": [], "validation_test": []}
    assert (ds / "sft" / "train.jsonl").is_file()
    assert (ds / "sft" / "validation.jsonl").is_file()
    assert (ds / "sft" / "test.jsonl").is_file()
