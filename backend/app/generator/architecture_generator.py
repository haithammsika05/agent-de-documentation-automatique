"""Module 4.4 — Générateur de documentation d'architecture et diagramme Mermaid basé sur les dépendances réelles."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any


def _classify_layer(file_path: str) -> str:
    lower = file_path.lower()
    if any(k in lower for k in ("route", "api/", "/api", "endpoint", "controller", "main.py", "server.")):
        return "API & Routes"
    if any(k in lower for k in ("service", "usecase", "business")):
        return "Services"
    if any(k in lower for k in ("model", "schema", "entity", "dto")):
        return "Modèles & Schémas"
    if any(k in lower for k in ("analyzer", "parser", "detector", "scanner", "extractor")):
        return "Analyseurs"
    if any(k in lower for k in ("generator", "rag", "llm", "incremental")):
        return "Génération & IA"
    return "Autres modules"


def _resolve_internal_edges(modules: list[dict[str, Any]]) -> list[tuple[int, int]]:
    """Identifie les dépendances internes réelles entre modules à partir des imports AST."""
    path_to_idx: dict[str, int] = {}
    dotted_to_idx: dict[str, int] = {}

    for idx, mod in enumerate(modules):
        fpath = str(mod.get("file_path", ""))
        path_to_idx[fpath] = idx
        stem_path = str(Path(fpath).with_suffix("")).replace("\\", "/")
        dotted = stem_path.replace("/", ".")
        dotted_to_idx[dotted] = idx
        if dotted.endswith(".__init__"):
            dotted_to_idx[dotted[:-9]] = idx
        # Accepter aussi les suffixes (ex. app.services.user_service vs services.user_service)
        parts = dotted.split(".")
        for start in range(1, len(parts)):
            dotted_to_idx.setdefault(".".join(parts[start:]), idx)

    edges: set[tuple[int, int]] = set()
    for src_idx, mod in enumerate(modules):
        src_dir = Path(str(mod.get("file_path", ""))).parent
        for imp in mod.get("imports", []):
            imp_str = str(imp).strip()
            target_idx = dotted_to_idx.get(imp_str)
            if target_idx is None and imp_str.startswith("."):
                # Import relatif JS/TS
                rel_clean = (src_dir / imp_str).as_posix()
                for ext in ("", ".js", ".jsx", ".ts", ".tsx", "/index.js", "/index.ts"):
                    candidate = Path(rel_clean + ext).as_posix()
                    if candidate in path_to_idx:
                        target_idx = path_to_idx[candidate]
                        break
            if target_idx is not None and target_idx != src_idx:
                edges.add((src_idx, target_idx))
    return sorted(edges)


def generate_architecture_doc(
    scan_result: dict[str, Any],
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any],
) -> str:
    """Génère un document d'architecture avec un diagramme Mermaid en couches et dépendances réelles."""
    project_name = scan_result.get("project_name", "Projet")
    modules = extracted_code.get("modules", [])[:40]
    endpoints = endpoints_result.get("endpoints", [])[:25]

    file_to_mod_idx = {mod.get("file_path", ""): idx for idx, mod in enumerate(modules)}
    layers: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for idx, mod in enumerate(modules):
        layers[_classify_layer(str(mod.get("file_path", "")))].append((idx, mod))

    mermaid_lines = [
        "```mermaid",
        "flowchart TD",
        f'    PROJ["Projet: {project_name}"]',
    ]

    for layer_idx, (layer_name, items) in enumerate(layers.items()):
        subgraph_id = f"L{layer_idx}"
        mermaid_lines.append(f'    subgraph {subgraph_id}["{layer_name}"]')
        for idx, mod in items:
            label = mod.get("file_path", f"module_{idx}")
            mermaid_lines.append(f'        M{idx}["{label}"]')
        mermaid_lines.append("    end")

    edges = _resolve_internal_edges(modules)
    connected_targets = {dst for _, dst in edges}
    for src_idx, dst_idx in edges:
        mermaid_lines.append(f"    M{src_idx} --> M{dst_idx}")

    for idx, _ in enumerate(modules):
        if idx not in connected_targets and not any(s == idx for s, _ in edges):
            mermaid_lines.append(f"    PROJ --> M{idx}")

    if endpoints:
        mermaid_lines.append('    subgraph API["Endpoints API"]')
        for idx, ep in enumerate(endpoints):
            mermaid_lines.append(f'        EP{idx}["{ep["method"]} {ep["path"]}"]')
        mermaid_lines.append("    end")
        for idx, ep in enumerate(endpoints):
            owner_idx = file_to_mod_idx.get(ep.get("file_path", ""))
            if owner_idx is not None:
                mermaid_lines.append(f"    M{owner_idx} --> EP{idx}")
            else:
                mermaid_lines.append(f"    PROJ --> EP{idx}")

    mermaid_lines.append("```")

    layer_summary = [
        f"- **{layer}** : " + ", ".join(f"`{m['file_path']}`" for _, m in items)
        for layer, items in layers.items()
    ]
    edge_summary = [
        f"- `{modules[s]['file_path']}` → `{modules[d]['file_path']}`"
        for s, d in edges
    ]

    lines = [
        f"# Architecture — {project_name}",
        "",
        "## Vue d'ensemble",
        f"- **Modules sources analysés :** {len(extracted_code.get('modules', []))}",
        f"- **Endpoints API exposés :** {len(endpoints_result.get('endpoints', []))}",
        f"- **Dépendances internes détectées :** {len(edges)}",
        f"- **Dépendances externes/internes :** {', '.join(extracted_code.get('dependencies', [])) or 'Aucune'}",
        "",
        "## Organisation par couches",
        *(layer_summary or ["- Aucun module détecté."]),
        "",
        "## Dépendances inter-modules vérifiées",
        *(edge_summary or ["- Aucun import interne inter-modules détecté."]),
        "",
        "## Diagramme d'architecture (Mermaid)",
        "",
        *mermaid_lines,
        "",
    ]
    return "\n".join(lines)
