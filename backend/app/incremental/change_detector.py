"""Détection des fichiers ajoutés, modifiés et supprimés par empreintes SHA-256 et `git diff`."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def detect_file_changes(
    previous_hashes: dict[str, str],
    current_hashes: dict[str, str],
) -> dict[str, list[str]]:
    """Compare deux dictionnaires de hash et retourne added, modified, deleted."""
    prev_keys = set(previous_hashes.keys())
    curr_keys = set(current_hashes.keys())

    added = sorted(curr_keys - prev_keys)
    deleted = sorted(prev_keys - curr_keys)
    modified = sorted(
        k for k in (prev_keys & curr_keys) if previous_hashes[k] != current_hashes[k]
    )

    return {
        "added": added,
        "modified": modified,
        "deleted": deleted,
    }


def detect_git_diff_changes(
    project_path: Path,
    base_ref: str = "HEAD~1",
) -> dict[str, Any] | None:
    """Détecte les fichiers modifiés via `git diff` sans exécuter le code du dépôt."""
    root = project_path.expanduser().resolve()
    try:
        inside = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if inside.returncode != 0 or inside.stdout.strip().lower() != "true":
            return None
    except Exception:
        return None

    added: set[str] = set()
    modified: set[str] = set()
    deleted: set[str] = set()

    if base_ref.upper() == "WORKING":
        cmd = ["git", "-C", str(root), "diff", "--name-status", "HEAD"]
    else:
        # Vérifier que base_ref existe (sinon utiliser l'arbre vide Git pour le 1er commit)
        verify = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", base_ref],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        effective_ref = base_ref if verify.returncode == 0 else "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
        cmd = ["git", "-C", str(root), "diff", "--name-status", effective_ref, "HEAD"]

    res = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
    if res.returncode != 0:
        return None

    for raw_line in res.stdout.splitlines():
        parts = raw_line.strip().split("\t")
        if len(parts) < 2:
            continue
        status_code = parts[0]
        if status_code.startswith("R") and len(parts) >= 3:
            deleted.add(parts[1].replace("\\", "/"))
            added.add(parts[2].replace("\\", "/"))
        elif status_code == "A":
            added.add(parts[1].replace("\\", "/"))
        elif status_code == "D":
            deleted.add(parts[1].replace("\\", "/"))
        else:
            modified.add(parts[1].replace("\\", "/"))

    if base_ref.upper() == "WORKING":
        untracked = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if untracked.returncode == 0:
            for u in untracked.stdout.splitlines():
                if u.strip():
                    added.add(u.strip().replace("\\", "/"))

    return {
        "strategy": "git_diff",
        "base_ref": base_ref,
        "added": sorted(added),
        "modified": sorted(modified),
        "deleted": sorted(deleted),
    }
