import ast
import re
from pathlib import Path
from typing import Any

from app.llm.ollama_service import explain_code


IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__",
    "node_modules", "dist", "build", ".idea",
    ".pytest_cache", ".mypy_cache"
}

SENSITIVE_FILE_NAMES = {
    ".env", "secrets.py", "credentials.py",
    ".env.local", ".env.production"
}

SUPPORTED_EXTENSIONS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".css": "css"
}

MAX_FILES = 100
MAX_ITEMS = 40
MAX_SOURCE_CHARS = 7000


def redact_secrets(source: str) -> str:
    patterns = [
        r'(?i)(api[_-]?key\s*[:=]\s*)["\'][^"\']+["\']',
        r'(?i)(secret[_-]?key\s*[:=]\s*)["\'][^"\']+["\']',
        r'(?i)(password\s*[:=]\s*)["\'][^"\']+["\']',
        r'(?i)(token\s*[:=]\s*)["\'][^"\']+["\']',
    ]

    for pattern in patterns:
        source = re.sub(
            pattern,
            lambda match: match.group(1) + '"[VALEUR_MASQUEE]"',
            source
        )

    return source


def extract_brace_block(source: str, opening_position: int) -> str:
    """Extrait un bloc délimité par des accolades."""
    opening = source.find("{", opening_position)

    if opening == -1:
        return source[opening_position:opening_position + 1000]

    depth = 0
    quote = None
    escaped = False

    for index in range(opening, len(source)):
        char = source[index]

        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue

        if char in ("'", '"', "`"):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1

            if depth == 0:
                return source[opening_position:index + 1]

    return source[opening_position:opening_position + 2000]


def extract_python_items(
    source: str,
    relative_path: str
) -> list[dict[str, Any]]:

    tree = ast.parse(source)
    items = []

    for node in tree.body:
        if isinstance(
            node,
            (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            segment = ast.get_source_segment(source, node)

            if not segment:
                continue

            kind = "class" if isinstance(node, ast.ClassDef) else "function"

            items.append({
                "file": relative_path,
                "kind": kind,
                "name": node.name,
                "line": node.lineno,
                "language": "python",
                "source": segment
            })

    return items


def extract_javascript_items(
    source: str,
    relative_path: str,
    language: str
) -> list[dict[str, Any]]:

    items = []

    patterns = [
        (
            r'(?m)^\s*(?:export\s+)?(?:default\s+)?'
            r'(?:async\s+)?function\s+([A-Za-z_$][\w$]*)'
            r'\s*\([^)]*\)\s*\{',
            "function"
        ),
        (
            r'(?m)^\s*(?:export\s+)?(?:default\s+)?'
            r'class\s+([A-Za-z_$][\w$]*)[^{]*\{',
            "class"
        ),
        (
            r'(?m)^\s*(?:export\s+)?(?:const|let|var)\s+'
            r'([A-Za-z_$][\w$]*)\s*=\s*'
            r'(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>',
            "component_or_arrow_function"
        )
    ]

    for pattern, kind in patterns:
        for match in re.finditer(pattern, source):
            name = match.group(1)
            line = source.count("\n", 0, match.start()) + 1

            if kind == "component_or_arrow_function":
                block = extract_brace_block(source, match.end())
                segment = source[match.start():match.end()] + block
            else:
                # Conserver la d?claration et le corps complet.
                block = extract_brace_block(source, match.end() - 1)
                segment = source[match.start():match.end() - 1] + block

            items.append({
                "file": relative_path,
                "kind": kind,
                "name": name,
                "line": line,
                "language": language,
                "source": segment
            })

    # Évite les doublons de détection
    unique_items = {}
    for item in items:
        key = (item["name"], item["line"])
        unique_items[key] = item

    return list(unique_items.values())


def extract_css_items(
    source: str,
    relative_path: str
) -> list[dict[str, Any]]:

    items = []

    pattern = r'(?m)^\s*([^@{}\n][^{]*)\{'

    for match in re.finditer(pattern, source):
        selector = match.group(1).strip()

        if not selector or len(selector) > 200:
            continue

        if selector.startswith("@"):
            continue

        segment = extract_brace_block(source, match.start())
        line = source.count("\n", 0, match.start()) + 1

        items.append({
            "file": relative_path,
            "kind": "css_selector",
            "name": selector,
            "line": line,
            "language": "css",
            "source": segment
        })

    return items


def extract_documentable_items(
    source: str,
    relative_path: str,
    language: str = "python"
) -> list[dict[str, Any]]:

    if language == "python":
        return extract_python_items(source, relative_path)

    if language in {"javascript", "typescript"}:
        return extract_javascript_items(
            source,
            relative_path,
            language
        )

    if language == "css":
        return extract_css_items(source, relative_path)

    return []


async def analyze_project_with_ai(
    project_path: str,
    max_items: int = MAX_ITEMS
) -> dict[str, Any]:

    root = Path(project_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Le dossier du projet est introuvable.")

    if not 1 <= max_items <= MAX_ITEMS:
        raise ValueError(
            f"max_items doit être compris entre 1 et {MAX_ITEMS}."
        )

    extracted_items = []
    file_errors = []
    scanned_files = 0

    for file_path in root.rglob("*"):
        if not file_path.is_file():
            continue

        relative = file_path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if file_path.name.lower() in SENSITIVE_FILE_NAMES:
            continue

        language = SUPPORTED_EXTENSIONS.get(file_path.suffix.lower())

        if not language:
            continue

        if scanned_files >= MAX_FILES:
            break

        try:
            if file_path.is_symlink():
                continue

            if file_path.stat().st_size > 1_000_000:
                continue

            source = file_path.read_text(encoding="utf-8-sig")
            scanned_files += 1

            try:
                items = extract_documentable_items(
                    source,
                    relative.as_posix(),
                    language
                )
                extracted_items.extend(items)

            except (SyntaxError, ValueError) as error:
                file_errors.append({
                    "file": relative.as_posix(),
                    "error": str(error)
                })

        except (OSError, UnicodeDecodeError) as error:
            file_errors.append({
                "file": relative.as_posix(),
                "error": str(error)
            })

        if len(extracted_items) >= max_items:
            break

    selected_items = extracted_items[:max_items]
    documentation = []

    for item in selected_items:
        safe_source = redact_secrets(item["source"])
        safe_source = safe_source[:MAX_SOURCE_CHARS]

        try:
            explanation = await explain_code(
                safe_source,
                language=item["language"]
            )

            documentation.append({
                "file": item["file"],
                "kind": item["kind"],
                "name": item["name"],
                "line": item["line"],
                "language": item["language"],
                "documentation": explanation,
                "status": "success"
            })

        except Exception as error:
            documentation.append({
                "file": item["file"],
                "kind": item["kind"],
                "name": item["name"],
                "line": item["line"],
                "language": item["language"],
                "error": str(error),
                "status": "error"
            })

    return {
        "project_name": root.name,
        "project_path": str(root),
        "scanned_files": scanned_files,
        "items_found": len(extracted_items),
        "items_analyzed": len(selected_items),
        "successful_items": sum(
            item["status"] == "success"
            for item in documentation
        ),
        "failed_items": sum(
            item["status"] == "error"
            for item in documentation
        ),
        "file_errors": file_errors,
        "documentation": documentation,
        "limit_reached": len(extracted_items) > max_items
    }
