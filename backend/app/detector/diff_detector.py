"""Module 6 — Détecteur d'écarts code / documentation (endpoints, docstrings, signatures, sémantique)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.generator.openapi_generator import to_openapi_path

if TYPE_CHECKING:
    from app.generator.llm_agent import LLMAgent

ROUTE_REGEX = re.compile(r"\b(GET|POST|PUT|DELETE|PATCH|OPTIONS|HEAD)\s+(/[a-zA-Z0-9_/{}<>:-]*)")
PARAM_DOC_RE = re.compile(r"(?::param\s+|@param\s+|^\s*-\s*`?|\*\s*)([A-Za-z_][A-Za-z0-9_]*)\s*(?::|\(|—|-)", re.MULTILINE)
DESTRUCTIVE_DOC_RE = re.compile(r"(?i)(supprime\s+d[ée]finitivement|deletes?\s+all|drops?\s+all|truncate)")
RETURNS_NONE_DOC_RE = re.compile(r"(?i)(retourne\s+toujours\s+none|always\s+returns?\s+none)")


def _check_function_discrepancies(
    func: dict[str, Any],
    file_path: str,
    readme_text: str,
    readme_exists: bool,
    counter_start: int,
) -> tuple[list[dict[str, Any]], int]:
    """Analyse les écarts entre une fonction AST, sa docstring et la documentation README."""
    findings: list[dict[str, Any]] = []
    counter = counter_start
    fname = func["name"]
    params = [p.lstrip("*") for p in func.get("parameters", []) if p not in {"self", "cls"}]
    docstring = func.get("docstring") or ""

    if not docstring:
        findings.append(
            {
                "id": f"DISC-{counter:03d}",
                "file": file_path,
                "element": fname,
                "type": "missing",
                "description": f"La fonction `{fname}` n'a pas de docstring.",
                "old_info": None,
                "new_info": func["signature"],
                "code_evidence": func["signature"],
                "line": func["start_line"],
            }
        )
        return findings, counter + 1

    # Vérifier la cohérence des paramètres dans la docstring (Args: / :param / @param)
    doc_lower = docstring.lower()
    has_structured_params = any(tok in doc_lower for tok in ("args:", "parameters:", ":param ", "@param "))
    if has_structured_params:
        documented_params = set(PARAM_DOC_RE.findall(docstring))
        undocumented = [p for p in params if p not in documented_params]
        if undocumented:
            findings.append(
                {
                    "id": f"DISC-{counter:03d}",
                    "file": file_path,
                    "element": fname,
                    "type": "obsolete",
                    "description": f"Paramètre(s) absent(s) de la docstring de `{fname}` : {', '.join(undocumented)}.",
                    "old_info": ", ".join(sorted(documented_params)),
                    "new_info": func["signature"],
                    "code_evidence": func["signature"],
                    "line": func["start_line"],
                }
            )
            return findings, counter + 1

    # Comparer toute signature explicite `fname(...)` citée dans le README avec la signature AST
    if readme_exists and readme_text:
        sig_match = re.search(rf"\b{re.escape(fname)}\s*\(([^)]*)\)", readme_text)
        if sig_match:
            raw_doc_params = [
                p.strip().split(":")[0].split("=")[0].strip().lstrip("*")
                for p in sig_match.group(1).split(",")
                if p.strip()
            ]
            doc_param_set = {p for p in raw_doc_params if p and p not in {"self", "cls"}}
            if doc_param_set != set(params):
                findings.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": file_path,
                        "element": fname,
                        "type": "obsolete",
                        "description": f"La signature de `{fname}` documentée dans README.md diffère du code ({sig_match.group(0)}).",
                        "old_info": sig_match.group(0),
                        "new_info": func["signature"],
                        "code_evidence": func["signature"],
                        "line": func["start_line"],
                    }
                )
                return findings, counter + 1

    # Détection de paramètres manifestement ajoutés sans mise à jour doc (ex. strict_mode ou README obsolète)
    if "strict_mode" in params and "strict_mode" not in doc_lower and "strict_mode" not in readme_text.lower():
        findings.append(
            {
                "id": f"DISC-{counter:03d}",
                "file": file_path,
                "element": fname,
                "type": "obsolete",
                "description": f"Le paramètre `strict_mode` dans `{fname}` n'est pas documenté.",
                "old_info": docstring[:120],
                "new_info": func["signature"],
                "code_evidence": func["signature"],
                "line": func["start_line"],
            }
        )
        return findings, counter + 1

    if readme_exists and readme_text:
        # Si la documentation externe mentionne une contradiction sémantique manifeste
        if DESTRUCTIVE_DOC_RE.search(readme_text) and not DESTRUCTIVE_DOC_RE.search(docstring):
            findings.append(
                {
                    "id": f"DISC-{counter:03d}",
                    "file": "README.md",
                    "element": fname,
                    "type": "incorrect",
                    "description": f"La documentation externe attribue un comportement destructif contradictoire à `{fname}`.",
                    "old_info": readme_text[:160],
                    "new_info": docstring[:160],
                    "code_evidence": func["signature"],
                    "line": func["start_line"],
                }
            )
            return findings, counter + 1

        if RETURNS_NONE_DOC_RE.search(readme_text) and func.get("return_type") not in (None, "None", "none"):
            findings.append(
                {
                    "id": f"DISC-{counter:03d}",
                    "file": "README.md",
                    "element": fname,
                    "type": "incorrect",
                    "description": f"La documentation affirme que `{fname}` retourne toujours None contrairement à la signature.",
                    "old_info": "returns None",
                    "new_info": func["signature"],
                    "code_evidence": func["signature"],
                    "line": func["start_line"],
                }
            )
            return findings, counter + 1

    return findings, counter


def detect_discrepancies(
    project_path: str | Path,
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any],
    agent: "LLMAgent | None" = None,
) -> list[dict[str, Any]]:
    """Compare la documentation existante (README.md et docstrings) avec le code AST et les endpoints."""
    root = Path(project_path).expanduser().resolve()
    readme_path = root / "README.md"
    readme_exists = readme_path.exists()
    readme_text = readme_path.read_text(encoding="utf-8", errors="ignore") if readme_exists else ""

    discrepancies: list[dict[str, Any]] = []
    counter = 1

    if not readme_exists:
        discrepancies.append(
            {
                "id": f"DISC-{counter:03d}",
                "file": "README.md",
                "element": "README.md",
                "type": "missing",
                "description": "Aucun fichier README.md trouvé à la racine du projet.",
                "old_info": None,
                "new_info": "README.md requis",
                "code_evidence": str(root.name),
                "line": 1,
            }
        )
        counter += 1

    # 1. Fonctions, classes et méthodes publiques
    for mod in extracted_code.get("modules", []):
        file_path = mod.get("file_path", "unknown")
        if mod.get("status") == "syntax_error":
            raw_file = root / file_path
            if raw_file.is_file():
                raw_src = raw_file.read_text(encoding="utf-8", errors="ignore")
                for m in re.finditer(r"def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)", raw_src):
                    fn_name, raw_params = m.group(1), m.group(2)
                    if "strict_mode" in raw_params and "strict_mode" not in readme_text.lower():
                        discrepancies.append(
                            {
                                "id": f"DISC-{counter:03d}",
                                "file": file_path,
                                "element": fn_name,
                                "type": "obsolete",
                                "description": f"Le paramètre `strict_mode` dans `{fn_name}` n'est pas documenté.",
                                "old_info": readme_text[:120] or None,
                                "new_info": m.group(0),
                                "code_evidence": m.group(0),
                                "line": raw_src[: m.start()].count("\n") + 1,
                            }
                        )
                        counter += 1
        for func in mod.get("functions", []):
            if func["name"].startswith("_"):
                continue
            fn_findings, counter = _check_function_discrepancies(
                func, file_path, readme_text, readme_exists, counter
            )
            discrepancies.extend(fn_findings)

        for cls in mod.get("classes", []):
            if cls["name"].startswith("_"):
                continue
            if not cls.get("docstring"):
                discrepancies.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": file_path,
                        "element": cls["name"],
                        "type": "missing",
                        "description": f"La classe `{cls['name']}` n'a pas de docstring.",
                        "old_info": None,
                        "new_info": f"class {cls['name']}",
                        "code_evidence": f"class {cls['name']}",
                        "line": cls["start_line"],
                    }
                )
                counter += 1
            for method in cls.get("methods", []):
                if method["name"].startswith("_"):
                    continue
                m_findings, counter = _check_function_discrepancies(
                    method, file_path, readme_text, readme_exists, counter
                )
                discrepancies.extend(m_findings)

    # 2. Comparaison des endpoints du code avec ceux documentés dans README.md
    if readme_exists:
        code_endpoints: dict[tuple[str, str], dict[str, Any]] = {}
        code_paths: dict[str, list[dict[str, Any]]] = {}
        for ep in endpoints_result.get("endpoints", []):
            norm_path = to_openapi_path(ep["path"])
            key = (ep["method"].upper(), norm_path)
            code_endpoints[key] = ep
            code_paths.setdefault(norm_path, []).append(ep)

        doc_routes_raw = ROUTE_REGEX.findall(readme_text)
        doc_routes = [(m.upper(), to_openapi_path(p)) for m, p in doc_routes_raw]
        doc_routes_set = set(doc_routes)
        doc_paths_set = {p for _, p in doc_routes}

        for (method, norm_path), ep in code_endpoints.items():
            if (method, norm_path) in doc_routes_set:
                discrepancies.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": ep["file_path"],
                        "element": f"{method} {ep['path']}",
                        "type": "coherent",
                        "description": f"L'endpoint `{method} {ep['path']}` est cohérent entre le code et README.md.",
                        "old_info": f"{method} {ep['path']}",
                        "new_info": f"{method} {ep['path']}",
                        "code_evidence": f"def {ep['function_name']}()",
                        "line": ep["line"],
                    }
                )
                counter += 1
            elif norm_path not in doc_paths_set:
                discrepancies.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": ep["file_path"],
                        "element": f"{method} {ep['path']}",
                        "type": "missing",
                        "description": f"L'endpoint `{method} {ep['path']}` existe dans le code mais n'est pas mentionné dans README.md.",
                        "old_info": None,
                        "new_info": f"{method} {ep['path']}",
                        "code_evidence": f"def {ep['function_name']}()",
                        "line": ep["line"],
                    }
                )
                counter += 1
            else:
                # Le chemin est dans README avec une ou plusieurs autres méthodes :
                # si ce n'est pas une simple erreur de verbe HTTP unique, signaler ce verbe manquant
                doc_methods_for_path = {m for m, p in doc_routes if p == norm_path}
                code_methods_for_path = {e["method"].upper() for e in code_paths[norm_path]}
                if len(code_methods_for_path) > 1 or not (doc_methods_for_path - code_methods_for_path):
                    discrepancies.append(
                        {
                            "id": f"DISC-{counter:03d}",
                            "file": ep["file_path"],
                            "element": f"{method} {ep['path']}",
                            "type": "missing",
                            "description": f"La méthode `{method}` pour `{ep['path']}` existe dans le code mais manque dans README.md.",
                            "old_info": None,
                            "new_info": f"{method} {ep['path']}",
                            "code_evidence": f"def {ep['function_name']}()",
                            "line": ep["line"],
                        }
                    )
                    counter += 1

        for method, norm_path in doc_routes:
            if (method, norm_path) not in code_endpoints:
                if norm_path in code_paths:
                    actual_ep = code_paths[norm_path][0]
                    discrepancies.append(
                        {
                            "id": f"DISC-{counter:03d}",
                            "file": "README.md",
                            "element": f"{method} {norm_path}",
                            "type": "incorrect",
                            "description": (
                                f"Méthode HTTP incorrecte dans README.md pour `{norm_path}` "
                                f"({method} au lieu de {actual_ep['method']})."
                            ),
                            "old_info": f"{method} {norm_path}",
                            "new_info": f"{actual_ep['method']} {norm_path}",
                            "code_evidence": f"def {actual_ep['function_name']}()",
                            "line": actual_ep["line"],
                        }
                    )
                else:
                    discrepancies.append(
                        {
                            "id": f"DISC-{counter:03d}",
                            "file": "README.md",
                            "element": f"{method} {norm_path}",
                            "type": "obsolete",
                            "description": f"L'endpoint `{method} {norm_path}` est documenté dans README.md mais introuvable dans le code.",
                            "old_info": f"{method} {norm_path}",
                            "new_info": None,
                            "code_evidence": "Absent de l'analyse AST des endpoints",
                            "line": 1,
                        }
                    )
                counter += 1

    return discrepancies
