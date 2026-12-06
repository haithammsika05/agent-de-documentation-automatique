"""ArchitectureGenerator: layers, module graph (for React Flow), Mermaid diagram and explanation."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

LAYER_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("Tests", ("test", "tests", "spec", "__tests__")),
    ("API / Controllers", ("routes", "routers", "router", "controllers", "controller", "api", "views", "endpoints", "handlers", "urls", "resources")),
    ("Services / Business logic", ("services", "service", "usecases", "domain", "logic", "core")),
    ("Data access", ("repositories", "repository", "repo", "dao", "db", "database", "persistence", "migrations", "store", "storage")),
    ("Models / Schemas", ("models", "model", "schemas", "schema", "entities", "entity", "dto", "dtos", "types")),
    ("Configuration", ("config", "settings", "conf")),
    ("Utilities", ("utils", "util", "helpers", "helper", "common", "lib", "shared")),
    ("Middleware", ("middleware", "middlewares")),
]
ENTRY_NAMES = {"main.py", "app.py", "server.js", "server.ts", "index.js", "index.ts", "manage.py", "wsgi.py", "asgi.py", "app.js", "main.ts"}
LAYER_ORDER = ["Entry point", "API / Controllers", "Middleware", "Services / Business logic", "Data access",
               "Models / Schemas", "Configuration", "Utilities", "Other", "Tests"]


def classify(path: str, module: dict | None = None) -> str:
    name = path.rsplit("/", 1)[-1]
    lower_parts = [p.lower() for p in path.split("/")]
    stem = re.sub(r"\.\w+$", "", name).lower()
    if name in ENTRY_NAMES and len(lower_parts) <= 3:
        return "Entry point"
    if name.endswith("Application.java"):
        return "Entry point"
    for layer, keys in LAYER_RULES:
        if any(p in keys for p in lower_parts[:-1]) or stem in keys or any(stem.endswith(k) for k in keys if len(k) > 4):
            return layer
    if module and module.get("endpoints"):
        return "API / Controllers"
    return "Other"


def build_architecture(modules: list[dict], dependencies: dict, endpoints: list[dict]) -> dict:
    layers: dict[str, list[str]] = defaultdict(list)
    layer_of: dict[str, str] = {}
    for m in modules:
        layer = classify(m["path"], m)
        layers[layer].append(m["path"])
        layer_of[m["path"]] = layer
    edges = dependencies.get("internal_edges", [])
    nodes = []
    ordered_layers = [l for l in LAYER_ORDER if l in layers]
    for col, layer in enumerate(ordered_layers):
        for row, path in enumerate(sorted(layers[layer])):
            mod = next(x for x in modules if x["path"] == path)
            nodes.append({
                "id": path, "label": path.rsplit("/", 1)[-1], "path": path, "layer": layer, "language": mod["language"],
                "functions": len(mod["functions"]), "classes": len(mod["classes"]), "endpoints": len(mod.get("endpoints", [])),
                "position": {"x": col * 280, "y": row * 110},
            })
    layer_edges = Counter((layer_of.get(e["source"]), layer_of.get(e["target"])) for e in edges)
    flows = [{"from": a, "to": b, "count": n} for (a, b), n in layer_edges.items() if a and b and a != b]
    entry = layers.get("Entry point", [])
    fan_in = Counter(e["target"] for e in edges)
    hubs = [p for p, _ in fan_in.most_common(3)]
    return {
        "layers": {k: sorted(v) for k, v in layers.items()},
        "nodes": nodes,
        "edges": [{"id": f"{e['source']}->{e['target']}", "source": e["source"], "target": e["target"]} for e in edges],
        "layer_flows": sorted(flows, key=lambda f: -f["count"]),
        "entry_points": entry,
        "hubs": hubs,
        "mermaid": to_mermaid(ordered_layers, layers, edges),
        "explanation": explain(ordered_layers, layers, flows, entry, hubs, endpoints, dependencies),
    }


def _mid(path: str) -> str:
    return re.sub(r"\W", "_", path)


def to_mermaid(ordered_layers: list[str], layers: dict[str, list[str]], edges: list[dict]) -> str:
    out = ["flowchart LR"]
    for i, layer in enumerate(ordered_layers):
        out.append(f'  subgraph L{i}["{layer}"]')
        for p in sorted(layers[layer]):
            out.append(f'    {_mid(p)}["{p}"]')
        out.append("  end")
    for e in edges:
        out.append(f"  {_mid(e['source'])} --> {_mid(e['target'])}")
    return "\n".join(out)


def explain(ordered_layers, layers, flows, entry, hubs, endpoints, dependencies) -> str:
    lines = ["# Architecture", ""]
    total = sum(len(v) for v in layers.values())
    lines.append(f"The project contains **{total} source module(s)** grouped into **{len(ordered_layers)} layer(s)** "
                 "inferred from folder and file names (heuristic classification).")
    lines += ["", "## Layers", ""]
    for layer in ordered_layers:
        lines.append(f"- **{layer}** ({len(layers[layer])}): " + ", ".join(f"`{p}`" for p in sorted(layers[layer])[:8])
                     + (" …" if len(layers[layer]) > 8 else ""))
    lines += ["", "## Entry points", ""]
    lines += [f"- `{p}`" for p in entry] or ["_No conventional entry point (main/app/server/index) was found._"]
    lines += ["", "## Data flow between layers", ""]
    if flows:
        for f in flows:
            lines.append(f"- {f['from']} → {f['to']} ({f['count']} import(s))")
    else:
        lines.append("_No import relationship between layers was detected._")
    if hubs:
        lines += ["", "## Most depended-upon modules", ""] + [f"- `{h}`" for h in hubs]
    if endpoints:
        fw = Counter(e["framework"] for e in endpoints)
        lines += ["", "## HTTP interface", "",
                  f"{len(endpoints)} REST endpoint(s) detected (" + ", ".join(f"{k}: {v}" for k, v in fw.items()) + ")."]
    ext = dependencies.get("external_packages", [])
    if ext:
        lines += ["", "## External dependencies (from imports)", "", ", ".join(f"`{e['name']}`" for e in ext[:20])]
    return "\n".join(lines) + "\n"
