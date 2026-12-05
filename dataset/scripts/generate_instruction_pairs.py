"""Génération de paires (instruction, input, output) par AST + Ollama « professeur » et filtre qualité."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.analyzer.ast_analyzer import analyze_python_source  # noqa: E402
from app.analyzer.ts_analyzer import analyze_js_ts_source  # noqa: E402
from app.generator.openapi_generator import validate_openapi_spec  # noqa: E402
from dataset.scripts.clean_data import (  # noqa: E402
    DATASET_FILES,
    is_minified_code,
    load_jsonl,
    sanitize_pii,
    sanitize_secrets,
    write_jsonl,
)
from dataset.scripts.split_dataset import verify_no_project_leakage  # noqa: E402

DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset"
SFT_DIR = DEFAULT_DATASET_DIR / "sft"
BACKTICK_IDENT_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_.]*)`")


def extract_ast_facts(code: str, file_path: str, language: str = "python") -> dict[str, Any]:
    """Extrait les faits AST (symboles, signatures, commentaires) sans jamais exécuter le code."""
    lang = language.lower()
    if lang in {"javascript", "typescript"} or file_path.endswith((".js", ".jsx", ".ts", ".tsx")):
        info = analyze_js_ts_source(code, file_path or "module.js")
    else:
        info = analyze_python_source(code, file_path or "module.py")

    symbols: set[str] = set()
    signatures: list[str] = []
    for fn in info.get("functions", []):
        symbols.add(fn["name"])
        signatures.append(fn["signature"])
        for p in fn.get("parameters", []):
            symbols.add(p.lstrip("*"))
    for cls in info.get("classes", []):
        symbols.add(cls["name"])
        for m in cls.get("methods", []):
            symbols.add(m["name"])
            symbols.add(f"{cls['name']}.{m['name']}")
            signatures.append(m["signature"])
            for p in m.get("parameters", []):
                symbols.add(p.lstrip("*"))

    return {
        "status": info.get("status"),
        "signatures": signatures,
        "symbols": symbols,
        "comments": info.get("comments", []),
        "imports": info.get("imports", []),
    }


def call_ollama_teacher(
    instruction: str,
    input_text: str,
    ollama_base_url: str = "http://localhost:11434",
    model: str = "qwen2.5-coder:7b",
    timeout_sec: float = 25.0,
) -> str | None:
    """Appelle un modèle Ollama « professeur » pour générer la cible `output`."""
    prompt = (
        "Tu es un professeur d'ingénierie logicielle produisant des données d'entraînement "
        "strictement fidèles au code fourni.\n"
        "N'invente AUCUN nom de fonction, classe, paramètre ou route absent de l'entrée.\n\n"
        f"### Instruction:\n{instruction}\n\n"
        f"### Entrée:\n{input_text}\n\n"
        "### Réponse attendue:"
    )
    url = f"{ollama_base_url.rstrip('/')}/api/generate"
    try:
        resp = httpx.post(
            url,
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.1},
            },
            timeout=httpx.Timeout(timeout_sec, connect=1.5),
        )
        resp.raise_for_status()
        text = resp.json().get("response", "").strip()
        return text or None
    except Exception:
        return None


def verify_cited_symbols_in_code(output: str, code_input: str, ast_symbols: set[str] | None = None) -> bool:
    """Vérifie que les noms de symboles cités entre backticks existent dans le code ou l'AST."""
    ignored = {
        "str", "int", "float", "bool", "dict", "list", "none", "true", "false",
        "get", "post", "put", "delete", "patch", "json", "yaml", "openapi",
        "coherent", "missing", "obsolete", "incorrect", "strict_mode",
    }
    known = set(ast_symbols or set())
    known.update(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", code_input))

    for match in BACKTICK_IDENT_RE.finditer(output):
        token = match.group(1).strip()
        root = token.split(".")[0]
        if token.lower() in ignored or root.lower() in ignored:
            continue
        if token not in known and root not in known:
            return False
    return True


def quality_filter_pair(pair: dict[str, Any], ast_symbols: set[str] | None = None) -> tuple[bool, str]:
    """Filtre qualité : longueur, pas de code minifié, OpenAPI valide pour D3, symboles existants."""
    instruction = str(pair.get("instruction", "")).strip()
    inp = str(pair.get("input", "")).strip()
    out = str(pair.get("output", "")).strip()
    if len(instruction) < 10 or len(inp) < 10 or len(out) < 4:
        return False, "too_short"
    raw_code = str(pair.get("_raw_code", ""))
    if raw_code and is_minified_code(raw_code):
        return False, "minified_input"

    task_type = pair.get("task_type", "")
    if task_type == "api_documentation":
        try:
            spec = json.loads(out)
        except Exception:
            return False, "invalid_openapi_json"
        ok, errs = validate_openapi_spec(spec)
        if not ok:
            return False, f"invalid_openapi:{';'.join(errs[:2])}"
    elif task_type in {"docstring_generation", "project_documentation"}:
        if not verify_cited_symbols_in_code(out, inp, ast_symbols=ast_symbols):
            return False, "unverified_cited_symbol"

    return True, "ok"


def _build_pair_from_d1(
    row: dict[str, Any],
    use_ollama: bool,
    ollama_url: str,
    teacher_model: str,
) -> tuple[dict[str, Any], set[str]]:
    code = str(row.get("code", ""))
    facts = extract_ast_facts(code, str(row.get("file_path", "")), str(row.get("language", "python")))
    sig = row.get("signature", "")
    instruction = (
        f"Génère la docstring fidèle pour `{row.get('symbol')}` "
        f"dans `{row.get('file_path')}` en citant uniquement les éléments présents dans le code."
    )
    inp = (
        f"Fichier: {row.get('file_path')}\n"
        f"Signature AST: {sig}\n"
        f"Signatures détectées: {facts['signatures']}\n"
        f"Code:\n{code}"
    )
    output = None
    teacher_used = "reference_ast"
    if use_ollama:
        candidate = call_ollama_teacher(instruction, inp, ollama_url, teacher_model)
        if candidate and verify_cited_symbols_in_code(candidate, inp, facts["symbols"]):
            output = candidate
            teacher_used = f"ollama:{teacher_model}"
    if not output:
        output = str(row.get("reference_doc", ""))

    return (
        {
            "id": f"sft_{row['id']}",
            "source_dataset": "D1",
            "task_type": "docstring_generation",
            "repo": row["repo"],
            "license": row["license"],
            "split": row["split"],
            "teacher": teacher_used,
            "instruction": instruction,
            "input": inp,
            "output": output,
            "_raw_code": code,
        },
        facts["symbols"],
    )


def _build_pair_from_d2(row: dict[str, Any]) -> tuple[dict[str, Any], set[str]]:
    src_files = row.get("source_files", [])
    symbols: set[str] = set()
    ast_lines: list[str] = []
    raw_codes: list[str] = []
    for p in row.get("folder_structure", []):
        symbols.add(Path(p.rstrip("/")).stem)
    for sf in src_files[:5]:
        code_txt = sf.get("code", "")
        raw_codes.append(code_txt)
        f_facts = extract_ast_facts(code_txt, sf.get("file_path", ""), sf.get("language", "python"))
        symbols.update(f_facts["symbols"])
        ast_lines.append(f"- {sf.get('file_path')}: {f_facts['signatures'][:5]}")

    instruction = f"Rédige un résumé README structuré pour le projet `{row.get('project_name')}` basé sur l'arborescence et l'AST."
    tree_block = "\n".join(f"  {p}" for p in row.get("folder_structure", [])[:35])
    inp = (
        f"Projet: {row.get('project_name')} ({row.get('framework')})\n"
        f"Arborescence:\n{tree_block}\n"
        f"Signatures AST:\n" + "\n".join(ast_lines)
    )
    out = str(row.get("readme_original", ""))[:3000]
    return (
        {
            "id": f"sft_{row['id']}",
            "source_dataset": "D2",
            "task_type": "project_documentation",
            "repo": row["repo"],
            "license": row["license"],
            "split": row["split"],
            "teacher": "reference_project",
            "instruction": instruction,
            "input": inp,
            "output": out,
            "_raw_code": "\n".join(raw_codes),
        },
        symbols,
    )


def _build_pair_from_d3(row: dict[str, Any]) -> tuple[dict[str, Any], set[str]]:
    code = str(row.get("code", ""))
    facts = extract_ast_facts(code, str(row.get("file_path", "")), "python")
    instruction = "Produis une spécification OpenAPI 3.0.3 JSON valide pour cet endpoint API sans inventer de champs."
    inp = (
        f"Framework: {row.get('framework')}\n"
        f"Endpoint: {row.get('http_methods')} {row.get('endpoint_path')}\n"
        f"Paramètres AST: {json.dumps(row.get('parameters', []), ensure_ascii=False)}\n"
        f"Code:\n{code}"
    )
    out = json.dumps(row.get("reference_openapi", {}), ensure_ascii=False)
    return (
        {
            "id": f"sft_{row['id']}",
            "source_dataset": "D3",
            "task_type": "api_documentation",
            "repo": row["repo"],
            "license": row["license"],
            "split": row["split"],
            "teacher": "reference_openapi_ast",
            "instruction": instruction,
            "input": inp,
            "output": out,
        },
        facts["symbols"],
    )


def _build_pair_from_d4(row: dict[str, Any]) -> tuple[dict[str, Any], set[str]]:
    code = str(row.get("code", ""))
    facts = extract_ast_facts(code, str(row.get("file_path", "")), "python")
    instruction = (
        "Analyse le code et sa documentation existante puis classe l'écart parmi "
        "`coherent`, `missing`, `obsolete`, `incorrect` avec justification JSON."
    )
    inp = (
        f"Fichier: {row.get('file_path')} | Symbole: {row.get('symbol')}\n"
        f"Code:\n{code}\n\n"
        f"Documentation existante:\n{row.get('documentation', '')}"
    )
    out = json.dumps(
        {"label": row.get("label"), "explanation": row.get("explanation")},
        ensure_ascii=False,
    )
    return (
        {
            "id": f"sft_{row['id']}",
            "source_dataset": "D4",
            "task_type": "discrepancy_detection",
            "repo": row["repo"],
            "license": row["license"],
            "split": row["split"],
            "teacher": "annotated_discrepancy",
            "instruction": instruction,
            "input": inp,
            "output": out,
        },
        facts["symbols"],
    )


def generate_sft_dataset(
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    use_ollama: bool = False,
    ollama_url: str | None = None,
    teacher_model: str | None = None,
) -> dict[str, Any]:
    """Construit et filtre les paires (instruction, input, output) train/validation/test sans fuite."""
    eff_url = ollama_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    eff_model = teacher_model or os.getenv("LLM_MODEL", "qwen2.5-coder:7b")

    d1_rows = load_jsonl(dataset_dir / DATASET_FILES["D1"])
    d2_rows = load_jsonl(dataset_dir / DATASET_FILES["D2"])
    d3_rows = load_jsonl(dataset_dir / DATASET_FILES["D3"])
    d4_rows = load_jsonl(dataset_dir / DATASET_FILES["D4"])

    candidates: list[tuple[dict[str, Any], set[str]]] = []
    for r in d1_rows:
        candidates.append(_build_pair_from_d1(r, use_ollama, eff_url, eff_model))
    for r in d2_rows:
        candidates.append(_build_pair_from_d2(r))
    for r in d3_rows:
        candidates.append(_build_pair_from_d3(r))
    for r in d4_rows:
        candidates.append(_build_pair_from_d4(r))

    kept: list[dict[str, Any]] = []
    rejected: dict[str, int] = {}
    for pair, ast_symbols in candidates:
        # Nettoyage final secrets / PII
        pair["input"], _ = sanitize_pii(sanitize_secrets(pair["input"])[0])
        pair["output"], _ = sanitize_pii(sanitize_secrets(pair["output"])[0])
        ok, reason = quality_filter_pair(pair, ast_symbols=ast_symbols)
        pair.pop("_raw_code", None)
        if ok:
            kept.append(pair)
        else:
            rejected[reason] = rejected.get(reason, 0) + 1

    overlaps = verify_no_project_leakage(kept)
    if any(overlaps.values()):
        raise ValueError(f"Fuite détectée dans le split SFT : {overlaps}")

    sft_out = dataset_dir / "sft"
    sft_out.mkdir(parents=True, exist_ok=True)
    by_split = {
        "train": [p for p in kept if p["split"] == "train"],
        "validation": [p for p in kept if p["split"] == "validation"],
        "test": [p for p in kept if p["split"] == "test"],
    }
    write_jsonl(sft_out / "train.jsonl", by_split["train"])
    write_jsonl(sft_out / "validation.jsonl", by_split["validation"])
    write_jsonl(sft_out / "test.jsonl", by_split["test"])

    summary = {
        "total_candidates": len(candidates),
        "total_kept": len(kept),
        "rejected": rejected,
        "splits": {k: len(v) for k, v in by_split.items()},
        "leakage": overlaps,
        "use_ollama_teacher": use_ollama,
        "teacher_model": eff_model if use_ollama else "deterministic_ast_reference",
    }
    (sft_out / "sft_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Génération SFT (instruction, input, output) + filtre qualité.")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--use-ollama", action="store_true", help="Utilise le modèle Ollama professeur si accessible.")
    parser.add_argument("--ollama-url", type=str, default=None)
    parser.add_argument("--model", type=str, default=None)
    args = parser.parse_args()

    res = generate_sft_dataset(
        dataset_dir=args.dataset_dir,
        use_ollama=args.use_ollama,
        ollama_url=args.ollama_url,
        teacher_model=args.model,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
