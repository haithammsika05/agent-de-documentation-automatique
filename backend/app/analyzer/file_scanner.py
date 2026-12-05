"""Module 1 — Parcours et analyse de l'arborescence d'un projet logiciel."""

from pathlib import Path
from typing import Any

DEFAULT_EXCLUDED_DIRS: set[str] = {
    ".git",
    "venv",
    ".venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".idea",
    ".vscode",
    ".pytest_cache",
    ".mypy_cache",
}

LANGUAGE_BY_EXTENSION: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".md": "Markdown",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".json": "JSON",
    ".toml": "TOML",
    ".txt": "Text",
}

RELEVANT_EXTENSIONS: set[str] = {".py", ".js", ".jsx", ".ts", ".tsx", ".md", ".yml", ".yaml", ".json", ".toml"}


def detect_language(file_path: Path) -> str:
    """Retourne le langage détecté à partir de l'extension du fichier."""
    return LANGUAGE_BY_EXTENSION.get(file_path.suffix.lower(), "Unknown")


def build_tree(root: Path, excluded_dirs: set[str]) -> list[str]:
    """Construit une représentation textuelle de l'arborescence du projet."""
    lines: list[str] = [f"{root.name}/"]

    def _walk(current: Path, prefix: str) -> None:
        try:
            entries = sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return

        visible = [
            entry
            for entry in entries
            if not (entry.is_dir() and entry.name in excluded_dirs)
        ]

        for index, entry in enumerate(visible):
            is_last = index == len(visible) - 1
            connector = "└── " if is_last else "├── "
            if entry.is_dir():
                lines.append(f"{prefix}{connector}{entry.name}/")
                extension = "    " if is_last else "│   "
                _walk(entry, prefix + extension)
            else:
                lines.append(f"{prefix}{connector}{entry.name}")

    _walk(root, "")
    return lines


def scan_project(
    project_path: str | Path,
    excluded_dirs: set[str] | None = None,
    max_file_size_bytes: int = 2_000_000,
) -> dict[str, Any]:
    """Parcourt récursivement un projet et retourne sa structure et ses métadonnées."""
    root = Path(project_path).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Le dossier du projet est introuvable : {project_path}")

    excluded = excluded_dirs if excluded_dirs is not None else DEFAULT_EXCLUDED_DIRS
    files: list[dict[str, Any]] = []
    python_files: list[str] = []
    js_ts_files: list[str] = []
    languages_detected: set[str] = set()
    excluded_found: set[str] = set()
    read_errors: list[dict[str, str]] = []

    for entry in sorted(root.rglob("*")):
        relative = entry.relative_to(root)
        matched_excluded = [part for part in relative.parts if part in excluded]
        if matched_excluded:
            excluded_found.update(matched_excluded)
            continue

        if not entry.is_file():
            continue

        if entry.is_symlink():
            continue

        ext = entry.suffix.lower()
        language = detect_language(entry)
        if language != "Unknown":
            languages_detected.add(language)

        try:
            size_bytes = entry.stat().st_size
            if size_bytes > max_file_size_bytes:
                read_errors.append(
                    {
                        "file": relative.as_posix(),
                        "error": f"Fichier ignoré (taille {size_bytes} > {max_file_size_bytes} octets)",
                    }
                )
                continue
        except OSError as exc:
            read_errors.append({"file": relative.as_posix(), "error": str(exc)})
            continue

        rel_posix = relative.as_posix()
        is_python = ext == ".py"
        is_js_ts = ext in {".js", ".jsx", ".ts", ".tsx"}
        if is_python:
            python_files.append(rel_posix)
        elif is_js_ts:
            js_ts_files.append(rel_posix)

        files.append(
            {
                "path": rel_posix,
                "name": entry.name,
                "extension": ext,
                "language": language,
                "is_python": is_python,
                "is_js_ts": is_js_ts,
                "is_relevant": ext in RELEVANT_EXTENSIONS,
                "size_bytes": size_bytes,
            }
        )

    return {
        "project_name": root.name,
        "project_path": str(root),
        "total_files": len(files),
        "python_files_count": len(python_files),
        "python_files": python_files,
        "js_ts_files_count": len(js_ts_files),
        "js_ts_files": js_ts_files,
        "languages_detected": sorted(languages_detected),
        "excluded_dirs_found": sorted(excluded_found),
        "read_errors": read_errors,
        "tree": build_tree(root, excluded),
        "files": files,
    }
