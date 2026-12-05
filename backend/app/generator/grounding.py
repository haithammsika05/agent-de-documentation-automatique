"""Garde-fous anti-hallucination : inventaire AST des symboles et vérification des citations."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Mots-clés et types courants qui ne constituent pas une hallucination de symbole projet
COMMON_CODE_TOKENS: set[str] = {
    "str",
    "int",
    "float",
    "bool",
    "bytes",
    "list",
    "dict",
    "set",
    "tuple",
    "any",
    "none",
    "true",
    "false",
    "null",
    "undefined",
    "void",
    "number",
    "string",
    "boolean",
    "object",
    "array",
    "promise",
    "optional",
    "union",
    "callable",
    "self",
    "cls",
    "this",
    "return",
    "async",
    "await",
    "def",
    "class",
    "function",
    "const",
    "let",
    "var",
    "import",
    "export",
    "default",
    "get",
    "post",
    "put",
    "delete",
    "patch",
    "options",
    "head",
    "http",
    "https",
    "json",
    "yaml",
    "openapi",
    "readme.md",
    "modules.md",
    "openapi.yaml",
    "openapi.json",
    "architecture.md",
}

BACKTICK_RE = re.compile(r"`([^`\n]{1,120})`")
CITATION_RE = re.compile(r"\[([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+):(\d+)(?:-(\d+))?\]")


@dataclass
class GroundingInventory:
    """Inventaire vérifiable de tous les fichiers, symboles et lignes extraits par l'AST."""

    allowed_files: set[str] = field(default_factory=set)
    file_line_counts: dict[str, int] = field(default_factory=dict)
    allowed_symbols: set[str] = field(default_factory=set)
    citations: dict[str, str] = field(default_factory=dict)


@dataclass
class GroundingReport:
    """Résultat de la vérification anti-hallucination sur une sortie LLM."""

    is_grounded: bool
    unknown_identifiers: list[str]
    invalid_citations: list[str]
    valid_citations: list[str]
    score: float


def build_module_inventory(module_info: dict[str, Any]) -> GroundingInventory:
    """Construit l'inventaire autorisé à partir d'un seul module analysé statiquement."""
    return build_project_inventory({"modules": [module_info]}, None)


def build_project_inventory(
    extracted_code: dict[str, Any],
    endpoints_result: dict[str, Any] | None = None,
) -> GroundingInventory:
    """Construit l'inventaire complet des fichiers, symboles et lignes vérifiables d'un projet."""
    inv = GroundingInventory()

    for mod in extracted_code.get("modules", []):
        file_path = str(mod.get("file_path", "")).strip()
        if file_path:
            inv.allowed_files.add(file_path)
            inv.allowed_symbols.add(file_path)
            inv.file_line_counts[file_path] = max(1, int(mod.get("lines") or 1))

        mod_name = str(mod.get("module_name", "")).strip()
        if mod_name:
            inv.allowed_symbols.add(mod_name)

        for imp in mod.get("imports", []):
            inv.allowed_symbols.add(str(imp))
            inv.allowed_symbols.add(str(imp).split(".")[0])

        for dep in mod.get("dependencies", []):
            inv.allowed_symbols.add(str(dep))

        for func in mod.get("functions", []):
            _register_function(inv, file_path, func)

        for cls in mod.get("classes", []):
            cls_name = str(cls.get("name", "")).strip()
            if cls_name:
                inv.allowed_symbols.add(cls_name)
                line = cls.get("start_line", 1)
                inv.citations.setdefault(cls_name, f"[{file_path}:{line}]")
            for base in cls.get("bases", []):
                inv.allowed_symbols.add(str(base))
            for attr in cls.get("attributes", []):
                inv.allowed_symbols.add(str(attr))
            for method in cls.get("methods", []):
                _register_function(inv, file_path, method, owner=cls_name)

    if endpoints_result:
        for ep in endpoints_result.get("endpoints", []):
            ep_file = str(ep.get("file_path", "")).strip()
            if ep_file:
                inv.allowed_files.add(ep_file)
                inv.allowed_symbols.add(ep_file)
            for key in ("path", "function_name", "request_body", "response_type", "framework"):
                val = str(ep.get(key, "")).strip()
                if val and val not in {"none", "unknown"}:
                    inv.allowed_symbols.add(val)
            for p in ep.get("path_parameters", []):
                inv.allowed_symbols.add(str(p))
            for q in ep.get("query_parameters", []):
                if isinstance(q, dict) and q.get("name"):
                    inv.allowed_symbols.add(str(q["name"]))

    return inv


def _register_function(
    inv: GroundingInventory, file_path: str, func: dict[str, Any], owner: str | None = None
) -> None:
    name = str(func.get("name", "")).strip()
    if name:
        inv.allowed_symbols.add(name)
        if owner:
            inv.allowed_symbols.add(f"{owner}.{name}")
        line = func.get("start_line", 1)
        inv.citations.setdefault(name, f"[{file_path}:{line}]")
    sig = str(func.get("signature", "")).strip()
    if sig:
        inv.allowed_symbols.add(sig)
    ret = str(func.get("return_type") or "").strip()
    if ret:
        inv.allowed_symbols.add(ret)
    for param in func.get("parameters", []):
        inv.allowed_symbols.add(str(param).lstrip("*"))


def _is_known_token(token: str, inv: GroundingInventory) -> bool:
    cleaned = token.strip().rstrip("()")
    if not cleaned or len(cleaned) <= 1:
        return True
    if cleaned.lower() in COMMON_CODE_TOKENS:
        return True
    if cleaned in inv.allowed_symbols or cleaned in inv.allowed_files:
        return True
    # Accepter une citation [file:line] ou file:line
    if ":" in cleaned:
        left, _, right = cleaned.partition(":")
        if left in inv.allowed_files and right.replace("-", "").isdigit():
            return True
    # Accepter une signature partielle ou un nom qualifié si la racine appartient à l'AST
    base = cleaned.split("(")[0].split(".")[0].strip()
    if base in inv.allowed_symbols or base.lower() in COMMON_CODE_TOKENS:
        return True
    # Accepter une route ou méthode + chemin connue
    for method in ("GET ", "POST ", "PUT ", "DELETE ", "PATCH ", "OPTIONS ", "HEAD "):
        if cleaned.upper().startswith(method):
            path_part = cleaned[len(method) :].strip()
            if path_part in inv.allowed_symbols:
                return True
    return False


def verify_text_grounding(text: str, inv: GroundingInventory) -> GroundingReport:
    """Vérifie que les identifiants entre backticks et les citations `[fichier:ligne]` existent."""
    if not text.strip():
        return GroundingReport(
            is_grounded=False,
            unknown_identifiers=[],
            invalid_citations=[],
            valid_citations=[],
            score=0.0,
        )

    unknown: list[str] = []
    checked_tokens = 0
    for match in BACKTICK_RE.finditer(text):
        token = match.group(1).strip()
        if " " in token and not token.upper().startswith(("GET ", "POST ", "PUT ", "DELETE ", "PATCH ")):
            # Expression multi-mots : vérifier les sous-identifiants ressemblant à du code
            continue
        checked_tokens += 1
        if not _is_known_token(token, inv):
            unknown.append(token)

    valid_cits: list[str] = []
    invalid_cits: list[str] = []
    for match in CITATION_RE.finditer(text):
        fpath, start_s, end_s = match.group(1), match.group(2), match.group(3)
        start_line = int(start_s)
        end_line = int(end_s) if end_s else start_line
        cit_str = match.group(0)
        if fpath not in inv.allowed_files:
            invalid_cits.append(cit_str)
            continue
        max_lines = inv.file_line_counts.get(fpath, 10**6)
        if start_line < 1 or end_line < start_line or start_line > max_lines:
            invalid_cits.append(cit_str)
            continue
        valid_cits.append(cit_str)

    total_checks = max(1, checked_tokens + len(valid_cits) + len(invalid_cits))
    errors = len(unknown) + len(invalid_cits)
    score = round(max(0.0, 1.0 - (errors / total_checks)), 4)

    return GroundingReport(
        is_grounded=(len(unknown) == 0 and len(invalid_cits) == 0),
        unknown_identifiers=sorted(set(unknown)),
        invalid_citations=invalid_cits,
        valid_citations=valid_cits,
        score=score,
    )
