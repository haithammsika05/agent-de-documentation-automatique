"""Nettoyage, déduplication, filtrage de licences et suppression de secrets pour D1..D5."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_DIR = PROJECT_ROOT / "dataset"

ALLOWED_LICENSES = {
    "MIT",
    "BSD-3-Clause",
    "BSD-2-Clause",
    "Apache-2.0",
    "ISC",
    "PSF-2.0",
    "CodeSearchNet/OpenSource-Attributed",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("hardcoded_credential", re.compile(r"(?i)(api_key|secret_key|password|token)\s*=\s*['\"][A-Za-z0-9_\-]{12,}['\"]")),
    ("openai_key", re.compile(r"sk-[A-Za-z0-9]{20,}")),
    ("github_pat", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)Bearer\s+[A-Za-z0-9\-._~+/]+=*")),
]

PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTED]"),
    ("ipv4", re.compile(r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:(?:25[0-5]|2[0-4]\d|1?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|1?\d\d?)\b"), "[IP_REDACTED]"),
    ("phone", re.compile(r"(?<!\w)(?:\+?\d{1,3}[-.\s])?(?:\(\d{2,4}\)|\d{2,4})[-.\s]\d{3,4}[-.\s]\d{4}(?!\w)"), "[PHONE_REDACTED]"),
]

REQUIRED_FIELDS: dict[str, set[str]] = {
    "D1": {"id", "repo", "commit", "license", "language", "file_path", "symbol", "code", "signature", "reference_doc", "split"},
    "D2": {"id", "project_name", "github_url", "commit", "license", "language", "framework", "folder_structure", "readme_original", "source_files", "split"},
    "D3": {"id", "repo", "commit", "license", "framework", "file_path", "endpoint_path", "http_methods", "parameters", "responses", "code", "reference_openapi", "split"},
    "D4": {"id", "repo", "commit", "license", "file_path", "symbol", "code", "documentation", "discrepancy_type", "explanation", "label", "split", "is_synthetic"},
    "D5": {"id", "task_type", "repo", "commit", "license", "file_path", "symbol", "split", "dataset_role"},
}

DATASET_FILES: dict[str, Path] = {
    "D1": Path("D1_code_docstrings") / "data.jsonl",
    "D2": Path("D2_projects") / "projects.jsonl",
    "D3": Path("D3_api_openapi") / "api.jsonl",
    "D4": Path("D4_anomalies") / "anomalies.jsonl",
    "D5": Path("D5_test") / "test.jsonl",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Charge un fichier JSONL en ignorant les lignes vides."""
    if not path.is_file():
        raise FileNotFoundError(f"Fichier JSONL introuvable : {path}")
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped:
            rows.append(json.loads(stripped))
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    """Exporte une liste de dictionnaires au format JSONL UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def normalize_text(value: str) -> str:
    """Normalise les fins de ligne, supprime les caractères nuls et les espaces superflus."""
    cleaned = value.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in cleaned.split("\n")]
    return "\n".join(lines).strip()


def sanitize_secrets(text: str) -> tuple[str, int]:
    """Remplace toute chaîne ressemblant à un secret par `[REDACTED]` et compte les occurrences."""
    total_hits = 0
    sanitized = text
    for _, pattern in SECRET_PATTERNS:
        sanitized, count = pattern.subn("[REDACTED]", sanitized)
        total_hits += count
    return sanitized, total_hits


def sanitize_pii(text: str) -> tuple[str, int]:
    """Anonymise les données personnelles (emails, adresses IP, téléphones)."""
    total_hits = 0
    sanitized = text
    for _, pattern, replacement in PII_PATTERNS:
        sanitized, count = pattern.subn(replacement, sanitized)
        total_hits += count
    return sanitized, total_hits


def is_minified_code(code: str, file_path: str = "") -> bool:
    """Détecte le code minifié ou obfusqué (fichiers .min.*, lignes très longues)."""
    if file_path.lower().endswith((".min.js", ".min.css", ".bundle.js")):
        return True
    lines = [ln for ln in code.splitlines() if ln.strip()]
    if not lines:
        return False
    max_len = max(len(ln) for ln in lines)
    avg_len = sum(len(ln) for ln in lines) / len(lines)
    if max_len > 500 and avg_len > 200:
        return True
    if len(lines) <= 2 and len(code) > 400 and code.count(";") >= 8:
        return True
    return False


def _clean_recursive(obj: Any) -> tuple[Any, int, int]:
    """Normalise et nettoie récursivement les chaînes (secrets + données personnelles)."""
    if isinstance(obj, str):
        norm = normalize_text(obj)
        no_sec, sec_hits = sanitize_secrets(norm)
        no_pii, pii_hits = sanitize_pii(no_sec)
        return no_pii, sec_hits, pii_hits
    if isinstance(obj, list):
        new_list = []
        sec_hits = 0
        pii_hits = 0
        for item in obj:
            cleaned_item, sh, ph = _clean_recursive(item)
            new_list.append(cleaned_item)
            sec_hits += sh
            pii_hits += ph
        return new_list, sec_hits, pii_hits
    if isinstance(obj, dict):
        new_dict = {}
        sec_hits = 0
        pii_hits = 0
        for k, v in obj.items():
            cleaned_val, sh, ph = _clean_recursive(v)
            new_dict[k] = cleaned_val
            sec_hits += sh
            pii_hits += ph
        return new_dict, sec_hits, pii_hits
    return obj, 0, 0


def _dedup_key(dataset_key: str, row: dict[str, Any]) -> str:
    """Calcule une clé de déduplication sémantique selon le type de dataset."""
    if dataset_key == "D1":
        raw = f"{row.get('repo')}|{row.get('symbol')}|{row.get('code')}|{row.get('reference_doc')}"
    elif dataset_key == "D2":
        raw = f"{row.get('github_url')}|{row.get('commit')}"
    elif dataset_key == "D3":
        raw = f"{row.get('repo')}|{row.get('endpoint_path')}|{row.get('http_methods')}|{row.get('code')}"
    elif dataset_key == "D4":
        raw = f"{row.get('repo')}|{row.get('symbol')}|{row.get('label')}|{row.get('code')}|{row.get('documentation')}"
    else:
        raw = f"{row.get('task_type')}|{row.get('repo')}|{row.get('symbol')}|{row.get('label', '')}|{row.get('code', '')}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def clean_dataset_records(
    dataset_key: str,
    records: list[dict[str, Any]],
    allowed_licenses: set[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Nettoie, vérifie les champs/licences, supprime les doublons et neutralise les secrets."""
    licenses_ok = allowed_licenses or ALLOWED_LICENSES
    required = REQUIRED_FIELDS[dataset_key]

    cleaned_rows: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    seen_ids: set[str] = set()
    report = {
        "input_count": len(records),
        "output_count": 0,
        "dropped_missing_fields": 0,
        "dropped_license": 0,
        "dropped_duplicates": 0,
        "dropped_minified": 0,
        "dropped_quality": 0,
        "secrets_redacted": 0,
        "pii_redacted": 0,
    }

    for row in records:
        if not required.issubset(row.keys()):
            report["dropped_missing_fields"] += 1
            continue

        if str(row.get("license", "")).strip() not in licenses_ok:
            report["dropped_license"] += 1
            continue

        code_val = str(row.get("code", ""))
        if code_val and is_minified_code(code_val, str(row.get("file_path", ""))):
            report["dropped_minified"] += 1
            continue

        cleaned_row, secret_hits, pii_hits = _clean_recursive(row)
        report["secrets_redacted"] += secret_hits
        report["pii_redacted"] += pii_hits

        # Contrôle qualité minimal
        if dataset_key == "D1":
            if len(cleaned_row.get("code", "")) < 20 or len(cleaned_row.get("reference_doc", "")) < 10:
                report["dropped_quality"] += 1
                continue
        elif dataset_key == "D4":
            if cleaned_row.get("label") not in {"coherent", "obsolete", "missing", "incorrect"}:
                report["dropped_quality"] += 1
                continue

        dedup = _dedup_key(dataset_key, cleaned_row)
        row_id = str(cleaned_row.get("id", ""))
        if dedup in seen_keys or (row_id and row_id in seen_ids):
            report["dropped_duplicates"] += 1
            continue

        seen_keys.add(dedup)
        if row_id:
            seen_ids.add(row_id)
        cleaned_rows.append(cleaned_row)

    report["output_count"] = len(cleaned_rows)
    return cleaned_rows, report


def clean_all_datasets(dataset_dir: Path) -> dict[str, dict[str, int]]:
    """Nettoie les cinq fichiers JSONL D1..D5 et retourne le rapport par dataset."""
    reports: dict[str, dict[str, int]] = {}
    for key, rel_path in DATASET_FILES.items():
        target = dataset_dir / rel_path
        rows = load_jsonl(target)
        cleaned, report = clean_dataset_records(key, rows)
        write_jsonl(target, cleaned)
        reports[key] = report
    return reports


def main() -> None:
    parser = argparse.ArgumentParser(description="Nettoyage et déduplication des datasets AutoDoc AI.")
    parser.add_argument("--dataset-dir", type=Path, default=DEFAULT_DATASET_DIR)
    args = parser.parse_args()

    reports = clean_all_datasets(args.dataset_dir)
    print(json.dumps(reports, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
