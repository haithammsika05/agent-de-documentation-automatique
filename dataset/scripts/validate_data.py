"""Validation complète de la qualité des datasets D1..D5 et export des statistiques réelles."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from dataset.scripts.clean_data import (
    ALLOWED_LICENSES,
    DATASET_FILES,
    REQUIRED_FIELDS,
    SECRET_PATTERNS,
    is_minified_code,
    load_jsonl,
)
from dataset.scripts.split_dataset import verify_no_project_leakage

try:
    from openapi_spec_validator import validate as openapi_validate
except ImportError:  # pragma: no cover
    openapi_validate = None

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset"

ALLOWED_SPLITS = {"train", "validation", "test"}
ALLOWED_D4_LABELS = {"coherent", "obsolete", "missing", "incorrect"}


def _find_secret_hits(obj: Any) -> list[str]:
    hits: list[str] = []
    if isinstance(obj, str):
        for name, pat in SECRET_PATTERNS:
            if pat.search(obj):
                hits.append(name)
    elif isinstance(obj, list):
        for item in obj:
            hits.extend(_find_secret_hits(item))
    elif isinstance(obj, dict):
        for val in obj.values():
            hits.extend(_find_secret_hits(val))
    return hits


def validate_single_dataset(dataset_key: str, rows: list[dict[str, Any]]) -> list[str]:
    """Valide les contraintes de schéma, licence, sécurité et qualité d'un dataset."""
    errors: list[str] = []
    required = REQUIRED_FIELDS[dataset_key]
    seen_ids: set[str] = set()

    if not rows:
        return [f"{dataset_key} : fichier vide."]

    for idx, row in enumerate(rows):
        missing = required - set(row.keys())
        if missing:
            errors.append(f"{dataset_key}[{idx}] : champs manquants {sorted(missing)}")

        row_id = str(row.get("id", ""))
        if not row_id or row_id in seen_ids:
            errors.append(f"{dataset_key}[{idx}] : ID manquant ou dupliqué ({row_id})")
        seen_ids.add(row_id)

        lic = str(row.get("license", ""))
        if lic not in ALLOWED_LICENSES:
            errors.append(f"{dataset_key}[{idx}] : licence non autorisée ({lic})")

        split = str(row.get("split", ""))
        if split not in ALLOWED_SPLITS:
            errors.append(f"{dataset_key}[{idx}] : split invalide ({split})")

        secret_hits = _find_secret_hits(row)
        if secret_hits:
            errors.append(f"{dataset_key}[{idx}] : secret potentiel détecté ({secret_hits})")

        if row.get("code") and is_minified_code(str(row["code"]), str(row.get("file_path", ""))):
            errors.append(f"{dataset_key}[{idx}] : code minifié détecté")

        if dataset_key == "D3":
            spec = row.get("reference_openapi")
            if (
                not isinstance(spec, dict)
                or not str(spec.get("openapi", "")).startswith("3.")
                or not isinstance(spec.get("paths"), dict)
            ):
                errors.append(f"D3[{idx}] : reference_openapi invalide")

        if dataset_key == "D4":
            label = row.get("label")
            if label not in ALLOWED_D4_LABELS:
                errors.append(f"D4[{idx}] : label invalide ({label})")
            if row.get("discrepancy_type") != label:
                errors.append(f"D4[{idx}] : discrepancy_type != label")
            if not isinstance(row.get("is_synthetic"), bool):
                errors.append(f"D4[{idx}] : is_synthetic doit être un booléen")

        if dataset_key == "D5":
            if split != "test":
                errors.append(f"D5[{idx}] : split doit être 'test' (trouvé '{split}')")
            if row.get("dataset_role") != "independent_holdout_test":
                errors.append(f"D5[{idx}] : dataset_role invalide")

    if dataset_key in {"D1", "D2", "D3", "D4"}:
        overlaps = verify_no_project_leakage(rows)
        for pair, repos in overlaps.items():
            if repos:
                errors.append(f"{dataset_key} : fuite entre splits ({pair}) sur {repos}")

    return errors


def compute_dataset_statistics(dataset_dir: Path) -> dict[str, Any]:
    """Calcule les statistiques réelles des 5 sous-datasets pour le Dashboard et la page Dataset."""
    all_rows: dict[str, list[dict[str, Any]]] = {
        key: load_jsonl(dataset_dir / rel_path) for key, rel_path in DATASET_FILES.items()
    }

    language_counts: Counter[str] = Counter()
    for key in ("D1", "D2", "D3", "D4"):
        for row in all_rows[key]:
            lang = str(row.get("language", "")).strip().lower()
            if lang:
                language_counts[lang] += 1

    d4_labels = Counter(str(r.get("label", "")) for r in all_rows["D4"])
    d4_synthetic = Counter("synthetic" if r.get("is_synthetic") else "real" for r in all_rows["D4"])

    split_totals: Counter[str] = Counter()
    per_dataset_splits: dict[str, dict[str, int]] = {}
    for key in ("D1", "D2", "D3", "D4", "D5"):
        c = Counter(str(r.get("split", "")) for r in all_rows[key])
        per_dataset_splits[key] = dict(c)
        if key in {"D1", "D2", "D3", "D4"}:
            split_totals.update(c)

    licenses: Counter[str] = Counter()
    for key in ("D1", "D2", "D3", "D4", "D5"):
        for r in all_rows[key]:
            licenses[str(r.get("license", ""))] += 1

    sft_summary = {}
    sft_summary_file = dataset_dir / "sft" / "sft_summary.json"
    if sft_summary_file.is_file():
        try:
            sft_summary = json.loads(sft_summary_file.read_text(encoding="utf-8"))
        except Exception:
            sft_summary = {}

    stats: dict[str, Any] = {
        "counts": {
            "D1_code_docstrings": len(all_rows["D1"]),
            "D2_projects": len(all_rows["D2"]),
            "D3_api_openapi": len(all_rows["D3"]),
            "D4_anomalies": len(all_rows["D4"]),
            "D5_test": len(all_rows["D5"]),
            "total_examples": sum(len(v) for v in all_rows.values()),
        },
        "languages": dict(language_counts),
        "d4_labels": dict(d4_labels),
        "d4_provenance": dict(d4_synthetic),
        "splits_by_dataset": per_dataset_splits,
        "splits_total_d1_to_d4": dict(split_totals),
        "d3_frameworks": dict(Counter(str(r.get("framework", "")) for r in all_rows["D3"])),
        "d5_task_types": dict(Counter(str(r.get("task_type", "")) for r in all_rows["D5"])),
        "licenses": dict(licenses),
    }
    if sft_summary:
        stats["sft_summary"] = sft_summary
    return stats


def validate_all_datasets(dataset_dir: Path, write_stats: bool = True) -> dict[str, Any]:
    """Valide tous les datasets D1..D5 et vérifie l'isolation de D5."""
    all_errors: list[str] = []
    loaded: dict[str, list[dict[str, Any]]] = {}

    for key, rel_path in DATASET_FILES.items():
        rows = load_jsonl(dataset_dir / rel_path)
        loaded[key] = rows
        all_errors.extend(validate_single_dataset(key, rows))

    # Vérifier qu'aucun dépôt train/validation ne fuite dans D5
    non_test_repos = {
        str(r.get("repo"))
        for key in ("D1", "D2", "D3", "D4")
        for r in loaded[key]
        if r.get("split") in {"train", "validation"} and r.get("repo")
    }
    for idx, row in enumerate(loaded["D5"]):
        if row.get("repo") in non_test_repos:
            all_errors.append(f"D5[{idx}] : fuite du dépôt {row.get('repo')} présent en train/validation")

    stats = compute_dataset_statistics(dataset_dir)
    if write_stats and not all_errors:
        stats_path = dataset_dir / "dataset_statistics.json"
        stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {"valid": len(all_errors) == 0, "errors": all_errors, "statistics": stats}


def main() -> None:
    parser = argparse.ArgumentParser(description="Validation qualité et génération des statistiques AutoDoc AI.")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument("--no-write-stats", action="store_true")
    args = parser.parse_args()

    result = validate_all_datasets(args.dataset_dir, write_stats=not args.no_write_stats)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
