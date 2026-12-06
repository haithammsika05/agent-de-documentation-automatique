"""ProjectScanner: walks a project tree, identifies languages and collects readable source files."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

LANGUAGE_BY_EXT = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".java": "java",
}
DOC_EXTS = {".md", ".rst", ".txt"}
CONFIG_FILES = {
    "requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "Pipfile", "package.json",
    "tsconfig.json", "pom.xml", "build.gradle", "build.gradle.kts", "Dockerfile", "docker-compose.yml",
    "openapi.json", "openapi.yaml", "openapi.yml", "manage.py",
}
IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env", ".env", "dist", "build",
    ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".ruff_cache", "target", ".next", "coverage",
    ".gradle", "site-packages", ".tox", "docuagent_output", "__MACOSX",
}


@dataclass
class ScannedFile:
    path: str  # relative posix path
    language: str | None
    size: int
    kind: str  # source | doc | config | other


@dataclass
class ScanResult:
    root: str
    files: list[ScannedFile] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def languages(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for f in self.files:
            if f.language:
                counts[f.language] = counts.get(f.language, 0) + 1
        return counts

    def tree(self) -> dict:
        """Nested dict {name, type, children} for the UI file explorer."""
        root: dict = {"name": Path(self.root).name, "type": "dir", "path": "", "children": []}
        for f in sorted(self.files, key=lambda x: x.path):
            node = root
            parts = f.path.split("/")
            for i, part in enumerate(parts[:-1]):
                sub = next((c for c in node["children"] if c["name"] == part and c["type"] == "dir"), None)
                if sub is None:
                    sub = {"name": part, "type": "dir", "path": "/".join(parts[: i + 1]), "children": []}
                    node["children"].append(sub)
                node = sub
            node["children"].append(
                {"name": parts[-1], "type": "file", "path": f.path, "language": f.language, "kind": f.kind, "size": f.size}
            )
        return root


class ProjectScanner:
    def __init__(self, max_files: int = 5000, max_file_kb: int = 512) -> None:
        self.max_files = max_files
        self.max_bytes = max_file_kb * 1024

    @staticmethod
    def is_ignored_dir(name: str) -> bool:
        return name in IGNORED_DIRS or (name.startswith(".") and name not in {".github"})

    def scan(self, root: Path) -> ScanResult:
        root = root.resolve()
        result = ScanResult(root=str(root))
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not self.is_ignored_dir(d))
            for name in sorted(filenames):
                full = Path(dirpath) / name
                if full.is_symlink():
                    result.skipped.append(f"{full.relative_to(root).as_posix()} (symlink)")
                    continue
                rel = full.relative_to(root).as_posix()
                ext = full.suffix.lower()
                lang = LANGUAGE_BY_EXT.get(ext)
                if ext in {".min.js"} or name.endswith(".min.js") or name.endswith(".d.ts"):
                    lang = None
                kind = "source" if lang else "doc" if ext in DOC_EXTS else "config" if name in CONFIG_FILES else "other"
                if kind == "other":
                    continue
                size = full.stat().st_size
                if size > self.max_bytes:
                    result.skipped.append(f"{rel} (too large)")
                    continue
                if len(result.files) >= self.max_files:
                    result.skipped.append(f"{rel} (file limit reached)")
                    continue
                result.files.append(ScannedFile(path=rel, language=lang, size=size, kind=kind))
        return result


def read_text(path: Path) -> str:
    """Read a text file as UTF-8, tolerating encoding errors. Never executes anything."""
    return path.read_text(encoding="utf-8", errors="replace")
