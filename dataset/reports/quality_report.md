# DocuAgent-CodeDoc Dataset — Quality report

_Generated 2026-12-05T21:38:03+00:00 by `dataset/scripts/statistics.py` from the files on disk._

## Summary

- **Verified examples: 1214** (target 1500 — **not reached**, 286 missing).
- Raw candidates generated: 1500; rejected during cleaning: 0; exact duplicates: 0; near duplicates: 286; failed validation: 0.
- Sources: github = 230, synthetic = 984. `synthetic` examples are generated from hand-authored specifications and templates; they are **not** collected real-world data. `github` examples come from permissively licensed repositories with provenance (repo, commit, path).
- `verified: true` means the output was checked against an independent static re-analysis of the input (names, parameters, types, endpoints, status codes, drift types). It does **not** mean a human reviewed the prose.

## Category coverage

| Category | Verified | Target |
|---|---:|---:|
| functions | 337 | 350 |
| classes_modules | 249 | 250 |
| api | 166 | 300 |
| readme | 144 | 200 |
| architecture | 148 | 200 |
| drift | 170 | 200 |

## By task

| Task | Count |
|---|---:|
| function_documentation | 337 |
| drift_detection | 170 |
| api_documentation | 166 |
| architecture_explanation | 148 |
| module_documentation | 147 |
| readme_generation | 144 |
| class_documentation | 102 |

## By language

| Language | Count |
|---|---:|
| python | 663 |
| javascript | 207 |
| typescript | 198 |
| java | 146 |

## By framework

| Framework | Count |
|---|---:|
| none | 644 |
| Express | 153 |
| FastAPI | 127 |
| Flask | 102 |
| Spring Boot | 83 |
| Django | 40 |
| Standard | 31 |
| Starlette | 10 |
| Click | 8 |
| FastAPI/SQLModel | 7 |
| HTTPX | 5 |
| ASGI | 4 |

## By difficulty

| Difficulty | Count |
|---|---:|
| medium | 662 |
| easy | 299 |
| hard | 253 |

## By output origin

| Origin | Count |
|---|---:|
| authored_spec+static_analysis | 552 |
| template_description+static_analysis | 262 |
| static_analysis+original_docstring | 200 |
| authored_mutation+drift_detector | 170 |
| static_analysis | 30 |

## Lengths (characters)

| Field | min | median | mean | max |
|---|---:|---:|---:|---:|
| input | 67 | 853 | 1244.5 | 8507 |
| output | 63 | 695 | 954.5 | 6010 |

## Splits (80/10/10, grouped, leakage-checked)

| Split | Count |
|---|---:|
| train | 963 |
| validation | 130 |
| test | 121 |

Leakage check: **passed** — 59 connected groups (same spec / repository / API resource cluster) never cross splits.

## Rejections

### During generation (spec ↔ analyzer cross-check)

| Reason | Count |
|---|---:|
| real_function:license | 36 |
| real_function:duplicate | 36 |
| real_module:parse | 18 |
| drift:detector_mismatch | 9 |
| drift_readme:detector_mismatch | 7 |
| real_function:parse | 3 |
| function:spec_mismatch | 2 |

### During cleaning

| Reason | Count |
|---|---:|
| emails_masked | 2 |

### During validation

_None._

## Known limitations

- Most examples are synthetic: diversity is bounded by the number of authored specifications and templates. Near-duplicate removal (token 5-gram Jaccard ≥ 0.9 with identifiers normalised) deliberately discards template variants that differ only by names, which is why the verified count is below the raw count.
- Free-text descriptions in synthetic outputs come from the authored specs; they are consistent with the code by construction but were not individually reviewed by a human.
- Validation checks structural facts. It cannot prove that a natural-language description is the best possible one.

## Reaching the 1 500 target

The pipeline is progressive: add verified material and re-run `python -m dataset.scripts.run_pipeline`.
1. Import real, licence-compatible examples into `dataset/raw/imported/*.jsonl` (same schema, `source: imported`).
2. Add new specifications in `dataset/scripts/specs/` (functions, classes, API resources).
3. Every new row goes through the same cleaning, deduplication and validation — no row is counted until it is verified.
