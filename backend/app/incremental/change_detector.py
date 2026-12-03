"""Détection des fichiers ajoutés, modifiés et supprimés entre deux états."""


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
