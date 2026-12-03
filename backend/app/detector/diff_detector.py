"""Module 6 — Détecteur d'écarts déterministe entre le code actuel et la documentation existante."""

import re
from pathlib import Path
from typing import Any


def detect_discrepancies(
    project_path: str | Path,
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compare la documentation existante (README.md) avec le code AST et les endpoints détectés."""
    root = Path(project_path).expanduser().resolve()
    readme_path = root / "README.md"
    discrepancies: list[dict[str, Any]] = []
    counter = 1

    if not readme_path.exists():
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
        return discrepancies

    readme_text = readme_path.read_text(encoding="utf-8", errors="ignore")

    # 1. Vérifier les fonctions publiques sans docstring
    for mod in extracted_code.get("modules", []):
        file_path = mod.get("file_path", "unknown")
        for func in mod.get("functions", []):
            if func["name"].startswith("_"):
                continue
            if not func.get("docstring"):
                discrepancies.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": file_path,
                        "element": func["name"],
                        "type": "missing",
                        "description": f"La fonction `{func['name']}` n'a pas de docstring.",
                        "old_info": None,
                        "new_info": func["signature"],
                        "code_evidence": func["signature"],
                        "line": func["start_line"],
                    }
                )
                counter += 1

    # 2. Comparer les endpoints du code avec ceux documentés dans README.md
    code_endpoints = {(ep["method"], ep["path"]): ep for ep in endpoints_result.get("endpoints", [])}
    code_paths = {ep["path"]: ep for ep in endpoints_result.get("endpoints", [])}
    doc_routes = re.findall(r"\b(GET|POST|PUT|DELETE|PATCH)\s+(/[a-zA-Z0-9_/{}-]*)", readme_text)
    doc_routes_set = set(doc_routes)

    for (method, path), ep in code_endpoints.items():
        if (method, path) in doc_routes_set:
            discrepancies.append(
                {
                    "id": f"DISC-{counter:03d}",
                    "file": ep["file_path"],
                    "element": f"{method} {path}",
                    "type": "coherent",
                    "description": f"L'endpoint `{method} {path}` est cohérent entre le code et README.md.",
                    "old_info": f"{method} {path}",
                    "new_info": f"{method} {path}",
                    "code_evidence": f"def {ep['function_name']}()",
                    "line": ep["line"],
                }
            )
            counter += 1
        elif path not in readme_text:
            discrepancies.append(
                {
                    "id": f"DISC-{counter:03d}",
                    "file": ep["file_path"],
                    "element": f"{method} {path}",
                    "type": "missing",
                    "description": f"L'endpoint `{method} {path}` existe dans le code mais n'est pas mentionné dans README.md.",
                    "old_info": None,
                    "new_info": f"{method} {path}",
                    "code_evidence": f"def {ep['function_name']}()",
                    "line": ep["line"],
                }
            )
            counter += 1

    # 3. Vérifier les endpoints documentés dans README.md (incorrect vs obsolete)
    for method, path in doc_routes:
        if (method, path) not in code_endpoints:
            if path in code_paths:
                actual_ep = code_paths[path]
                discrepancies.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": "README.md",
                        "element": f"{method} {path}",
                        "type": "incorrect",
                        "description": f"Méthode HTTP incorrecte dans README.md pour `{path}` ({method} au lieu de {actual_ep['method']}).",
                        "old_info": f"{method} {path}",
                        "new_info": f"{actual_ep['method']} {path}",
                        "code_evidence": f"def {actual_ep['function_name']}()",
                        "line": actual_ep["line"],
                    }
                )
            else:
                discrepancies.append(
                    {
                        "id": f"DISC-{counter:03d}",
                        "file": "README.md",
                        "element": f"{method} {path}",
                        "type": "obsolete",
                        "description": f"L'endpoint `{method} {path}` est documenté dans README.md mais introuvable dans le code.",
                        "old_info": f"{method} {path}",
                        "new_info": None,
                        "code_evidence": "Absent de l'analyse AST des endpoints",
                        "line": 1,
                    }
                )
            counter += 1

    return discrepancies
