"""Découpage par projet (train / validation / test) sans fuite de données."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from dataset.scripts.clean_data import DATASET_FILES, load_jsonl, write_jsonl

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset"

TARGET_RATIOS = {"train": 0.70, "validation": 0.15, "test": 0.15}


def assign_repo_splits(
    records: list[dict[str, Any]],
    ratios: dict[str, float] | None = None,
    fixed_test_repos: set[str] | None = None,
) -> dict[str, str]:
    """Assigne chaque dépôt (`repo`) à exactement un split en ciblant 70/15/15."""
    target = ratios or TARGET_RATIOS
    repo_counts: Counter[str] = Counter(str(r["repo"]) for r in records if r.get("repo"))
    total = sum(repo_counts.values()) or 1

    mapping: dict[str, str] = {}
    split_counts: dict[str, int] = {"train": 0, "validation": 0, "test": 0}

    # Pré-assigner d'éventuels dépôts réservés au test indépendant
    for repo in sorted(fixed_test_repos or set()):
        if repo in repo_counts:
            mapping[repo] = "test"
            split_counts["test"] += repo_counts[repo]

    remaining_repos = sorted(
        (r for r in repo_counts if r not in mapping),
        key=lambda r: (-repo_counts[r], r),
    )

    for repo in remaining_repos:
        count = repo_counts[repo]
        best_split = min(
            ("train", "validation", "test"),
            key=lambda sp: (
                (split_counts[sp] + count) / total - target[sp],
                sp != "train",
            ),
        )
        mapping[repo] = best_split
        split_counts[best_split] += count

    return mapping


def apply_repo_splits(
    records: list[dict[str, Any]], repo_to_split: dict[str, str]
) -> list[dict[str, Any]]:
    """Applique la correspondance `repo -> split` aux enregistrements."""
    updated: list[dict[str, Any]] = []
    for row in records:
        new_row = dict(row)
        repo = str(new_row.get("repo", ""))
        if repo in repo_to_split:
            new_row["split"] = repo_to_split[repo]
        updated.append(new_row)
    return updated


def verify_no_project_leakage(records: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Vérifie qu'aucun dépôt n'apparaît dans plusieurs splits simultanément."""
    repos_per_split: dict[str, set[str]] = defaultdict(set)
    for row in records:
        repo = str(row.get("repo", "")).strip()
        split = str(row.get("split", "")).strip()
        if repo and split:
            repos_per_split[split].add(repo)

    overlaps = {
        "train_validation": sorted(repos_per_split["train"] & repos_per_split["validation"]),
        "train_test": sorted(repos_per_split["train"] & repos_per_split["test"]),
        "validation_test": sorted(repos_per_split["validation"] & repos_per_split["test"]),
    }
    return overlaps


def split_all_datasets(dataset_dir: Path, recompute: bool = False) -> dict[str, Any]:
    """Vérifie ou recalcule les splits par projet sur D1..D4 et synchronise D5."""
    d1_path = dataset_dir / DATASET_FILES["D1"]
    d2_path = dataset_dir / DATASET_FILES["D2"]
    d3_path = dataset_dir / DATASET_FILES["D3"]
    d4_path = dataset_dir / DATASET_FILES["D4"]
    d5_path = dataset_dir / DATASET_FILES["D5"]

    d1_rows = load_jsonl(d1_path)
    d2_rows = load_jsonl(d2_path)
    d3_rows = load_jsonl(d3_path)
    d4_rows = load_jsonl(d4_path)
    d5_rows = load_jsonl(d5_path)

    if recompute:
        test_repos = {str(r["repo"]) for r in d5_rows if r.get("repo")}
        repo_map = assign_repo_splits(d1_rows + d2_rows + d3_rows + d4_rows, fixed_test_repos=test_repos)
        d1_rows = apply_repo_splits(d1_rows, repo_map)
        d2_rows = apply_repo_splits(d2_rows, repo_map)
        d3_rows = apply_repo_splits(d3_rows, repo_map)
        d4_rows = apply_repo_splits(d4_rows, repo_map)

        write_jsonl(d1_path, d1_rows)
        write_jsonl(d2_path, d2_rows)
        write_jsonl(d3_path, d3_rows)
        write_jsonl(d4_path, d4_rows)

    summary: dict[str, Any] = {}
    for name, rows in [("D1", d1_rows), ("D2", d2_rows), ("D3", d3_rows), ("D4", d4_rows)]:
        counts = Counter(r.get("split") for r in rows)
        overlaps = verify_no_project_leakage(rows)
        summary[name] = {
            "total": len(rows),
            "splits": dict(counts),
            "leakage": overlaps,
        }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Contrôle et découpage par projet des datasets AutoDoc AI.")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    parser.add_argument(
        "--recompute",
        action="store_true",
        help="Recalcule l'attribution train/validation/test par dépôt (sinon vérifie les splits existants).",
    )
    args = parser.parse_args()

    summary = split_all_datasets(args.dataset_dir, recompute=args.recompute)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
