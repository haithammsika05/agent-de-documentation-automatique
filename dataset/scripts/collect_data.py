"""Collecte de données open source pour AutoDoc AI (D1 à D5).

Sources supportées :
- Dépôts GitHub open source (clonage shallow `--depth 1`, analyse AST statique sans exécution).
- CodeXGLUE (`google/code_x_glue_ct_code_to_text`) via l'API publique Hugging Face datasets-server.

Respecte les licences open source et ne fabrique aucune donnée collectée.
Les perturbations contrôlées de D4 (`missing`, `obsolete`, `incorrect`) sont
explicitement marquées `is_synthetic: true`.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset"

ALLOWED_LICENSES = {
    "MIT",
    "BSD-3-Clause",
    "BSD-2-Clause",
    "Apache-2.0",
    "ISC",
    "PSF-2.0",
    "CodeSearchNet/OpenSource-Attributed",
}

REPO_SPECS: list[dict[str, str]] = [
    # Train (~70%)
    {"repo": "pallets/click", "license": "BSD-3-Clause", "language": "Python", "framework": "Click", "split": "train"},
    {"repo": "pallets/flask", "license": "BSD-3-Clause", "language": "Python", "framework": "Flask", "split": "train"},
    {"repo": "tiangolo/fastapi", "license": "MIT", "language": "Python", "framework": "FastAPI", "split": "train"},
    {"repo": "encode/starlette", "license": "BSD-3-Clause", "language": "Python", "framework": "Starlette", "split": "train"},
    {"repo": "psf/requests", "license": "Apache-2.0", "language": "Python", "framework": "Standard", "split": "train"},
    {"repo": "theskumar/python-dotenv", "license": "BSD-3-Clause", "language": "Python", "framework": "Standard", "split": "train"},
    {"repo": "jd/tenacity", "license": "Apache-2.0", "language": "Python", "framework": "Standard", "split": "train"},
    {"repo": "expressjs/express", "license": "MIT", "language": "JavaScript", "framework": "Express", "split": "train"},
    # Validation (~15%)
    {"repo": "encode/httpx", "license": "BSD-3-Clause", "language": "Python", "framework": "HTTPX", "split": "validation"},
    {"repo": "arrow-py/arrow", "license": "Apache-2.0", "language": "Python", "framework": "Standard", "split": "validation"},
    {"repo": "pallets/markupsafe", "license": "BSD-3-Clause", "language": "Python", "framework": "Standard", "split": "validation"},
    {"repo": "fastapi/full-stack-fastapi-template", "license": "MIT", "language": "Python", "framework": "FastAPI", "split": "validation"},
    # Test (~15% - réservé au jeu de test indépendant D5)
    {"repo": "pallets/itsdangerous", "license": "BSD-3-Clause", "language": "Python", "framework": "Standard", "split": "test"},
    {"repo": "encode/uvicorn", "license": "BSD-3-Clause", "language": "Python", "framework": "ASGI", "split": "test"},
    {"repo": "tiangolo/sqlmodel", "license": "MIT", "language": "Python", "framework": "FastAPI/SQLModel", "split": "test"},
]

SECRET_PATTERNS = [
    re.compile(r"(?i)(api_key|secret_key|password|token)\s*=\s*['\"][A-Za-z0-9_\-]{12,}['\"]"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]


def make_session() -> requests.Session:
    """Crée une session HTTP avec tentatives automatiques en cas d'erreur transitoire."""
    session = requests.Session()
    retry = Retry(total=3, backoff_factor=1.5, status_forcelist=[429, 500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def contains_secret(text: str) -> bool:
    """Détecte la présence potentielle de secrets ou clés API dans un texte."""
    return any(pat.search(text) for pat in SECRET_PATTERNS)


def shallow_clone_repo(repo: str, clone_root: Path) -> tuple[Path, str]:
    """Clone un dépôt GitHub en `--depth 1` et retourne `(chemin_local, commit_sha)`."""
    safe_name = repo.replace("/", "__")
    dest = clone_root / safe_name
    if not (dest / ".git").exists():
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        url = f"https://github.com/{repo}.git"
        subprocess.run(
            ["git", "clone", "--depth", "1", "--quiet", url, str(dest)],
            check=True,
            timeout=120,
        )
    sha = subprocess.check_output(
        ["git", "-C", str(dest), "rev-parse", "HEAD"], text=True
    ).strip()
    return dest, sha


def build_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """Construit la signature lisible d'une fonction Python à partir de son AST."""
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    args_src = ast.unparse(node.args)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{prefix} {node.name}({args_src}){ret}"


def extract_python_functions(
    repo_dir: Path,
    repo: str,
    commit: str,
    license_id: str,
    split: str,
    max_items: int = 12,
) -> list[dict[str, Any]]:
    """Extrait des fonctions et docstrings réelles via `ast.parse` (sans exécution)."""
    records: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()

    py_files = sorted(
        p
        for p in repo_dir.rglob("*.py")
        if not any(
            part.startswith(".") or part in {"tests", "test", "docs", "docs_src", "__pycache__"}
            for part in p.relative_to(repo_dir).parts
        )
    )
    if not py_files:
        py_files = sorted(repo_dir.rglob("*.py"))

    for py_file in py_files:
        if len(records) >= max_items:
            break
        rel_path = py_file.relative_to(repo_dir).as_posix()
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source)
        except Exception:
            continue

        for node in ast.walk(tree):
            if len(records) >= max_items:
                break
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if node.name.startswith("_"):
                continue
            doc = ast.get_docstring(node)
            if not doc or len(doc.strip()) < 25:
                continue
            segment = ast.get_source_segment(source, node)
            if not segment or len(segment) < 60 or len(segment) > 2200:
                continue
            if contains_secret(segment) or contains_secret(doc):
                continue

            code_hash = hashlib.sha256(segment.encode("utf-8")).hexdigest()[:16]
            if code_hash in seen_hashes:
                continue
            seen_hashes.add(code_hash)

            records.append(
                {
                    "repo": repo,
                    "commit": commit,
                    "license": license_id,
                    "language": "python",
                    "file_path": rel_path,
                    "symbol": node.name,
                    "code": segment,
                    "signature": build_signature(node),
                    "reference_doc": doc.strip(),
                    "split": split,
                    "source": "github",
                    "is_synthetic": False,
                }
            )
    return records


def fetch_codexglue_samples(
    session: requests.Session,
    limit_per_lang: int = 12,
    reserved_repos: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Collecte des exemples réels depuis CodeXGLUE (`google/code_x_glue_ct_code_to_text`)."""
    collected: list[dict[str, Any]] = []
    reserved = reserved_repos or {spec["repo"] for spec in REPO_SPECS}
    configs = [("python", "train", 0), ("javascript", "train", 0), ("go", "train", 0)]

    for lang, split_name, offset in configs:
        url = (
            "https://datasets-server.huggingface.co/rows?"
            f"dataset=google/code_x_glue_ct_code_to_text&config={lang}&split={split_name}"
            f"&offset={offset}&length=35"
        )
        try:
            resp = session.get(url, timeout=25)
            resp.raise_for_status()
            rows = resp.json().get("rows", [])
        except Exception as exc:
            print(f"[WARN] CodeXGLUE ({lang}) inaccessible : {exc}")
            continue

        count = 0
        for item in rows:
            if count >= limit_per_lang:
                break
            row = item.get("row", {})
            repo = str(row.get("repo", "")).strip()
            code = str(row.get("original_string") or row.get("code") or "").strip()
            doc = str(row.get("docstring") or "").strip()
            sha = str(row.get("sha") or "").strip()
            path = str(row.get("path") or "").strip()
            symbol = str(row.get("func_name") or "").strip()

            if not (repo and code and doc and sha and path and symbol):
                continue
            if repo in reserved:
                continue
            if len(doc) < 25 or len(code) < 50 or len(code) > 2200:
                continue
            if contains_secret(code) or contains_secret(doc):
                continue

            first_line = code.splitlines()[0].strip()
            collected.append(
                {
                    "repo": repo,
                    "commit": sha,
                    "license": "CodeSearchNet/OpenSource-Attributed",
                    "language": lang,
                    "file_path": path,
                    "symbol": symbol,
                    "code": code,
                    "signature": first_line[:200],
                    "reference_doc": doc,
                    "split": "train",
                    "source": "codexglue",
                    "is_synthetic": False,
                }
            )
            count += 1
    return collected


def build_d2_project_record(
    repo_dir: Path, spec: dict[str, str], commit: str, idx: int
) -> dict[str, Any]:
    """Construit un enregistrement D2 (projet complet) à partir d'un dépôt cloné."""
    readme_text = ""
    for candidate in ["README.md", "README.rst", "readme.md", "README.txt"]:
        p = repo_dir / candidate
        if p.is_file():
            readme_text = p.read_text(encoding="utf-8", errors="ignore")[:8000]
            break

    all_paths: list[str] = []
    source_files: list[dict[str, str]] = []
    exts = {".py", ".js", ".ts"}

    for path in sorted(repo_dir.rglob("*")):
        rel = path.relative_to(repo_dir).as_posix()
        if rel.startswith(".git/") or rel == ".git":
            continue
        if len(all_paths) < 120:
            all_paths.append(rel + ("/" if path.is_dir() else ""))
        if path.is_file() and path.suffix in exts and len(source_files) < 5:
            if any(skip in rel.split("/") for skip in ("tests", "test", "docs", "docs_src")):
                continue
            content = path.read_text(encoding="utf-8", errors="ignore")
            if content.strip() and not contains_secret(content):
                source_files.append(
                    {
                        "file_path": rel,
                        "language": "python" if path.suffix == ".py" else "javascript",
                        "code": content[:3000],
                    }
                )

    return {
        "id": f"d2_{idx:04d}",
        "project_name": spec["repo"].split("/")[-1],
        "repo": spec["repo"],
        "github_url": f"https://github.com/{spec['repo']}",
        "commit": commit,
        "license": spec["license"],
        "language": spec["language"],
        "framework": spec["framework"],
        "folder_structure": all_paths,
        "readme_original": readme_text,
        "source_files": source_files,
        "split": spec["split"],
        "source": "github",
        "is_synthetic": False,
    }


def extract_api_endpoints_from_repo(
    repo_dir: Path, spec: dict[str, str], commit: str, max_items: int = 12
) -> list[dict[str, Any]]:
    """Extrait des endpoints FastAPI et Flask réels via AST."""
    endpoints: list[dict[str, Any]] = []
    http_methods_set = {"get", "post", "put", "delete", "patch", "options", "head", "route"}

    for py_file in sorted(repo_dir.rglob("*.py")):
        if len(endpoints) >= max_items:
            break
        rel_path = py_file.relative_to(repo_dir).as_posix()
        if any(skip in rel_path.split("/") for skip in ("tests", "test")):
            continue
        if spec["repo"] in {"tiangolo/fastapi", "pallets/flask", "tiangolo/sqlmodel"}:
            if not any(seg in rel_path for seg in ("docs_src", "examples", "tutorial")):
                continue
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source)
        except Exception:
            continue

        for node in ast.walk(tree):
            if len(endpoints) >= max_items:
                break
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                    continue
                method_attr = dec.func.attr.lower()
                if method_attr not in http_methods_set:
                    continue
                if not dec.args or not isinstance(dec.args[0], ast.Constant) or not isinstance(dec.args[0].value, str):
                    continue
                endpoint_path = dec.args[0].value

                methods = [method_attr.upper()] if method_attr != "route" else ["GET"]
                for kw in dec.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                        extracted = [
                            el.value.upper()
                            for el in kw.value.elts
                            if isinstance(el, ast.Constant) and isinstance(el.value, str)
                        ]
                        if extracted:
                            methods = extracted

                path_params = set(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", endpoint_path))
                path_params |= set(re.findall(r"<(?:[a-z]+:)?([A-Za-z_][A-Za-z0-9_]*)>", endpoint_path))
                params: list[dict[str, Any]] = []
                for arg in node.args.args:
                    if arg.arg in {"self", "cls"}:
                        continue
                    ann = ast.unparse(arg.annotation) if arg.annotation else "string"
                    location = "path" if arg.arg in path_params else "query_or_body"
                    params.append(
                        {
                            "name": arg.arg,
                            "in": location,
                            "required": arg.arg in path_params or (len(node.args.defaults) == 0),
                            "type": ann,
                        }
                    )

                doc = ast.get_docstring(node) or f"Endpoint {methods[0]} {endpoint_path} ({node.name})"
                segment = ast.get_source_segment(source, node) or ""
                if not segment or contains_secret(segment):
                    continue

                framework = "Flask" if "flask" in spec["repo"].lower() or method_attr == "route" else "FastAPI"
                ret_type = ast.unparse(node.returns) if node.returns else "application/json"
                responses = {"200": {"description": f"Successful response ({ret_type})"}}

                openapi_ref = {
                    "openapi": "3.0.3",
                    "info": {"title": spec["repo"], "version": commit[:8]},
                    "paths": {
                        endpoint_path: {
                            m.lower(): {
                                "summary": doc.splitlines()[0][:120],
                                "operationId": node.name,
                                "parameters": [
                                    {
                                        "name": p["name"],
                                        "in": "path" if p["in"] == "path" else "query",
                                        "required": bool(p["required"]),
                                        "schema": {"type": "string"},
                                    }
                                    for p in params
                                ],
                                "responses": {"200": {"description": "Successful Response"}},
                            }
                            for m in methods
                        }
                    },
                }

                endpoints.append(
                    {
                        "repo": spec["repo"],
                        "commit": commit,
                        "license": spec["license"],
                        "language": "python",
                        "framework": framework,
                        "file_path": rel_path,
                        "symbol": node.name,
                        "endpoint_path": endpoint_path,
                        "http_methods": methods,
                        "parameters": params,
                        "responses": responses,
                        "code": segment,
                        "reference_openapi": openapi_ref,
                        "split": spec["split"],
                        "source": "github",
                        "is_synthetic": False,
                    }
                )
    return endpoints


def strip_docstring_from_code(code: str) -> str:
    """Supprime la docstring d'une fonction Python via AST (sans exécution)."""
    try:
        tree = ast.parse(code)
        func = tree.body[0]
        if (
            isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef))
            and func.body
            and isinstance(func.body[0], ast.Expr)
            and isinstance(func.body[0].value, ast.Constant)
            and isinstance(func.body[0].value.value, str)
        ):
            func.body = func.body[1:] or [ast.Pass()]
            return ast.unparse(func)
    except Exception:
        pass
    return code


def build_d4_from_d1(d1_records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Construit D4 (`coherent`, `missing`, `obsolete`, `incorrect`) à partir de fonctions réelles."""
    d4: list[dict[str, Any]] = []
    by_split: dict[str, list[dict[str, Any]]] = {"train": [], "validation": [], "test": []}
    for rec in d1_records:
        if rec.get("source") == "github" and rec.get("language") == "python":
            by_split[rec["split"]].append(rec)

    targets = {"train": 14, "validation": 3, "test": 3}
    idx = 1
    for split_name, per_label_count in targets.items():
        pool = by_split[split_name]
        if not pool:
            continue
        usable = pool[: per_label_count * 4] if len(pool) >= per_label_count * 4 else pool

        for i in range(per_label_count):
            r_coh = usable[i % len(usable)]
            d4.append(
                {
                    "id": f"d4_{idx:04d}",
                    "repo": r_coh["repo"],
                    "commit": r_coh["commit"],
                    "license": r_coh["license"],
                    "language": "python",
                    "file_path": r_coh["file_path"],
                    "symbol": r_coh["symbol"],
                    "code": r_coh["code"],
                    "documentation": r_coh["reference_doc"],
                    "discrepancy_type": "coherent",
                    "explanation": "La docstring correspond fidèlement à la signature et au comportement du code source.",
                    "label": "coherent",
                    "split": split_name,
                    "is_synthetic": False,
                    "synthetic_method": None,
                }
            )
            idx += 1

            r_mis = usable[(i + per_label_count) % len(usable)]
            d4.append(
                {
                    "id": f"d4_{idx:04d}",
                    "repo": r_mis["repo"],
                    "commit": r_mis["commit"],
                    "license": r_mis["license"],
                    "language": "python",
                    "file_path": r_mis["file_path"],
                    "symbol": r_mis["symbol"],
                    "code": strip_docstring_from_code(r_mis["code"]),
                    "documentation": "",
                    "discrepancy_type": "missing",
                    "explanation": f"La fonction `{r_mis['symbol']}` ne possède aucune documentation (docstring absente).",
                    "label": "missing",
                    "split": split_name,
                    "is_synthetic": True,
                    "synthetic_method": "docstring_removed_from_real_function",
                }
            )
            idx += 1

            r_obs = usable[(i + 2 * per_label_count) % len(usable)]
            obsolete_code = r_obs["code"].replace(
                f"def {r_obs['symbol']}(", f"def {r_obs['symbol']}(strict_mode: bool = False, ", 1
            )
            if obsolete_code == r_obs["code"]:
                obsolete_code = r_obs["code"] + "\n# Updated parameter: strict_mode"
            d4.append(
                {
                    "id": f"d4_{idx:04d}",
                    "repo": r_obs["repo"],
                    "commit": r_obs["commit"],
                    "license": r_obs["license"],
                    "language": "python",
                    "file_path": r_obs["file_path"],
                    "symbol": r_obs["symbol"],
                    "code": obsolete_code,
                    "documentation": r_obs["reference_doc"],
                    "discrepancy_type": "obsolete",
                    "explanation": "La signature du code a évolué (ajout du paramètre `strict_mode`), mais la documentation n'a pas été mise à jour.",
                    "label": "obsolete",
                    "split": split_name,
                    "is_synthetic": True,
                    "synthetic_method": "added_undocumented_parameter_to_real_function",
                }
            )
            idx += 1

            r_inc = usable[(i + 3 * per_label_count) % len(usable)]
            d4.append(
                {
                    "id": f"d4_{idx:04d}",
                    "repo": r_inc["repo"],
                    "commit": r_inc["commit"],
                    "license": r_inc["license"],
                    "language": "python",
                    "file_path": r_inc["file_path"],
                    "symbol": r_inc["symbol"],
                    "code": r_inc["code"],
                    "documentation": (
                        f"Fonction `{r_inc['symbol']}` : supprime définitivement toutes les données en base "
                        "et retourne toujours None sans lever d'exception."
                    ),
                    "discrepancy_type": "incorrect",
                    "explanation": "La documentation décrit un comportement destructif et un type de retour erroné qui ne correspondent pas au code.",
                    "label": "incorrect",
                    "split": split_name,
                    "is_synthetic": True,
                    "synthetic_method": "contradictory_docstring_on_real_function",
                }
            )
            idx += 1

    return d4


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    """Écrit une liste de dictionnaires au format JSONL UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


def collect_all(dataset_dir: Path, clone_dir: Path, include_codexglue: bool = True) -> dict[str, int]:
    """Exécute la collecte complète D1..D5 et retourne le nombre d'exemples par dataset."""
    clone_dir.mkdir(parents=True, exist_ok=True)
    session = make_session()

    d1_records: list[dict[str, Any]] = []
    d2_records: list[dict[str, Any]] = []
    d3_records: list[dict[str, Any]] = []

    for idx, spec in enumerate(REPO_SPECS, start=1):
        if spec["license"] not in ALLOWED_LICENSES:
            raise ValueError(f"Licence non autorisée : {spec['license']}")
        repo_dir, sha = shallow_clone_repo(spec["repo"], clone_dir)
        d2_records.append(build_d2_project_record(repo_dir, spec, sha, idx))

        if spec["language"] == "Python":
            max_fn = 12 if spec["split"] == "train" else 10
            d1_records.extend(
                extract_python_functions(repo_dir, spec["repo"], sha, spec["license"], spec["split"], max_items=max_fn)
            )

        if spec["repo"] in {
            "tiangolo/fastapi",
            "pallets/flask",
            "tiangolo/sqlmodel",
            "fastapi/full-stack-fastapi-template",
        }:
            max_ep = 8 if spec["repo"] == "fastapi/full-stack-fastapi-template" else 12
            d3_records.extend(extract_api_endpoints_from_repo(repo_dir, spec, sha, max_items=max_ep))

    if include_codexglue:
        d1_records.extend(fetch_codexglue_samples(session, limit_per_lang=12))

    for i, rec in enumerate(d1_records, start=1):
        rec["id"] = f"d1_{i:04d}"
    for i, rec in enumerate(d3_records, start=1):
        rec["id"] = f"d3_{i:04d}"

    d4_records = build_d4_from_d1(d1_records)

    d5_records: list[dict[str, Any]] = []
    d5_idx = 1
    for task_type, source_rows in [
        ("docstring_generation", d1_records),
        ("api_documentation", d3_records),
        ("discrepancy_detection", d4_records),
    ]:
        for rec in source_rows:
            if rec.get("split") == "test":
                item = dict(rec)
                item["id"] = f"d5_{d5_idx:04d}"
                item["task_type"] = task_type
                item["dataset_role"] = "independent_holdout_test"
                d5_records.append(item)
                d5_idx += 1

    write_jsonl(dataset_dir / "D1_code_docstrings" / "data.jsonl", d1_records)
    write_jsonl(dataset_dir / "D2_projects" / "projects.jsonl", d2_records)
    write_jsonl(dataset_dir / "D3_api_openapi" / "api.jsonl", d3_records)
    write_jsonl(dataset_dir / "D4_anomalies" / "anomalies.jsonl", d4_records)
    write_jsonl(dataset_dir / "D5_test" / "test.jsonl", d5_records)

    return {
        "D1": len(d1_records),
        "D2": len(d2_records),
        "D3": len(d3_records),
        "D4": len(d4_records),
        "D5": len(d5_records),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Collecte des datasets open source AutoDoc AI (D1-D5).")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--clone-dir", type=Path, default=PROJECT_ROOT / ".cache_clones")
    parser.add_argument("--no-codexglue", action="store_true", help="Désactive l'appel réseau CodeXGLUE.")
    args = parser.parse_args()

    counts = collect_all(args.dataset_dir, args.clone_dir, include_codexglue=not args.no_codexglue)
    print(json.dumps(counts, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
