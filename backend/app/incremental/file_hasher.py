"""Calcul d'empreintes SHA-256 des fichiers d'un projet pour l'analyse incrémentale."""

import hashlib
from pathlib import Path


def compute_file_hash(file_path: Path) -> str:
    """Calcule le hash SHA-256 d'un fichier."""
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_project_hashes(project_path: Path, relative_files: list[str]) -> dict[str, str]:
    """Retourne un dictionnaire {chemin_relatif: sha256} pour les fichiers du projet."""
    hashes: dict[str, str] = {}
    for rel in relative_files:
        full_path = project_path / rel
        if full_path.is_file():
            try:
                hashes[rel] = compute_file_hash(full_path)
            except OSError:
                continue
    return hashes
