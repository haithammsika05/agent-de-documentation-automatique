
import hashlib
import json
from pathlib import Path

IGNORED = {
    ".git", ".venv", "venv", "__pycache__",
    "node_modules", "dist", "build"
}


def scan_project(project_path):
    root = Path(project_path).resolve()

    if not root.is_dir():
        raise ValueError("Projet introuvable")

    files = {}

    for path in root.rglob("*.py"):
        if any(
            part in IGNORED
            for part in path.relative_to(root).parts
        ):
            continue

        if path.stat().st_size > 1024 * 1024:
            continue

        relative = path.relative_to(root).as_posix()
        content = path.read_bytes()

        files[relative] = hashlib.sha256(content).hexdigest()

    return files


def detect_changes(project_path, snapshot_path):
    current = scan_project(project_path)
    snapshot = Path(snapshot_path)

    previous = {}

    if snapshot.exists():
        raw_data = snapshot.read_bytes()

        try:
            content = raw_data.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw_data.decode("utf-16")

        previous = json.loads(content)

    added = sorted(set(current) - set(previous))
    deleted = sorted(set(previous) - set(current))

    modified = sorted(
        name for name in set(current) & set(previous)
        if current[name] != previous[name]
    )

    snapshot.parent.mkdir(parents=True, exist_ok=True)

    snapshot.write_text(
        json.dumps(current, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    return {
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "total_changes": len(added) + len(modified) + len(deleted)
    }
def test_documentation_update():
    return "DocuGenius AI - mise à jour testée"
# Test de mise a jour automatique

# Test integration DocuGenius
