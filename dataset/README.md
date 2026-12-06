# DocuAgent-CodeDoc Dataset

Instruction dataset for teaching a code LLM (Qwen2.5-Coder) to write **faithful** technical documentation:
functions, classes, modules, REST APIs, READMEs, architecture explanations and documentation-drift reports.

> The current counts are **always** in [`reports/quality_report.md`](reports/quality_report.md) and
> [`reports/statistics.json`](reports/statistics.json). They are computed from the files and never written by hand.
> The target is 1,500 verified examples. The last run produced **1,214**, so the target is **not reached**
> (see "Reaching the target" below).

## Record format

```json
{
  "id": "DOC00042",
  "task_type": "function_documentation",
  "language": "python",
  "framework": null,
  "instruction": "Document this Python function in Markdown…",
  "input": "def compute_total(…): …",
  "output": "## `compute_total`\n\n**Signature:** …",
  "difficulty": "medium",
  "source": "synthetic",
  "verified": true,
  "license": "MIT (DocuAgent synthetic)",
  "provenance": {"generator": "dataset/scripts/generate_dataset.py"},
  "output_origin": "authored_spec+static_analysis",
  "group_keys": ["spec:fn:compute_total"],
  "facts": {"kind": "function", "name": "compute_total", "params": […], "returns": "float", "raises": […]}
}
```

| Field | Meaning |
|---|---|
| `task_type` | `function_documentation`, `class_documentation`, `module_documentation`, `api_documentation`, `readme_generation`, `architecture_explanation`, `drift_detection` |
| `source` | `github` = permissively licensed real code with `provenance` (repo, commit, path); `synthetic` = rendered from hand-authored specifications; `imported` = rows you add in `raw/imported/` |
| `verified` | `true` only when the output matched an **independent static re-analysis** of the input (see Validation). This does not mean a human reviewed the text. |
| `output_origin` | How the output was built, for example `static_analysis+original_docstring` or `authored_spec+static_analysis` |
| `group_keys` | Keys that link related examples (same spec, same repository, same API cluster). The split never separates linked examples. |
| `facts` | The structured facts the output must contain. Used by validation and evaluation. |

## Distribution targets

| Category | Target | Tasks |
|---|---:|---|
| Functions | 350 | `function_documentation` |
| Classes / modules | 250 | `class_documentation`, `module_documentation` |
| API | 300 | `api_documentation` (FastAPI, Flask, Django REST, Express JS/TS, Spring Boot) |
| README | 200 | `readme_generation` |
| Architecture | 200 | `architecture_explanation` |
| Drift | 200 | `drift_detection` (function docstrings and README vs code) |

## How the data is built

1. **Real code (`source: github`)**: functions, classes, modules and projects collected earlier from MIT, BSD and Apache-2.0 repositories (`raw/github_collected/`). Rows with any other licence are dropped. The output keeps the original docstring text, and every structured fact (types, parameters, raises) comes from the static analyzer.
2. **Synthetic code (`source: synthetic`)**: about 60 function specifications, 21 class specifications and 24 API resources, written by hand (`scripts/specs/`). Each is rendered into Python, JavaScript, TypeScript and Java, with several comment states, and into six web frameworks. The descriptions come from the spec. Names, signatures, types, endpoints and status codes come from the **DocuAgent static analyzer**, run on the rendered code. A rendering where the analyzer disagrees with the spec is discarded.
3. **Drift examples**: produced by controlled mutations (renamed, missing or extra parameter, wrong type or return, removed docstring, missing, removed or wrong-method endpoint in a README, outdated reference). They are kept only when the DocuAgent drift detector reports exactly the planted issue types.

Synthetic examples are **not** real-world data and are labelled `synthetic` throughout.

## Pipeline

```powershell
.venv\Scripts\python.exe -m dataset.scripts.run_pipeline
```

| Step | Script | Output |
|---|---|---|
| Generate | `generate_dataset.py` | `raw/codedoc_raw.jsonl` |
| Clean | `clean_dataset.py` | normalised text, size limits, secret scan, email masking, licence and provenance check → `processed/cleaned.jsonl` |
| Deduplicate | `deduplicate_dataset.py` | exact SHA-256, plus near-duplicates (Jaccard ≥ 0.9 on token 5-grams with identifiers normalised) → `processed/deduplicated.jsonl` |
| Validate | `validate_dataset.py` | static re-analysis of every input compared with the output → `processed/validated.jsonl` and `validation_rejected.jsonl` |
| Split | `split_dataset.py` | 80/10/10 with union-find on `group_keys` and a leakage check → `splits/` |
| Export | `export_alpaca.py`, `export_sharegpt.py` | `processed/alpaca/`, `processed/sharegpt/` |
| Report | `statistics.py` | `reports/statistics.json`, `reports/quality_report.md` |

Each step can also be run on its own: `python -m dataset.scripts.<step>`.

## Validation (what `verified: true` means)

| Task | Checked against the re-analysed input |
|---|---|
| Function | name, parameter names in order, parameter types, return type, raised exceptions |
| Class | the class exists, there are no invented methods or attributes, and every public method is documented |
| Module | the listed functions and classes equal the module's real ones; every documented symbol exists |
| API | the endpoint count, plus method, path, path and query parameters and status codes for every endpoint |
| README | overview metrics, the module table (class and function counts) and the endpoint table |
| Architecture | the module total, layer membership, and no invented file paths |
| Drift | valid JSON, known issue types, a consistent status, and the detector giving the same issue types again |

All Markdown outputs are also checked for structure (headings, balanced fences, regular tables) and for hallucinated symbols: a documented symbol must appear in the input.

## Reaching the target

The pipeline is progressive. To add examples:

1. Put licence-compatible rows in `raw/imported/*.jsonl` (same schema). They go through every check.
2. Or add specifications in `scripts/specs/`.
3. Re-run the pipeline. A row only counts once it is `verified`.

## Licence

The synthetic part is MIT. Rows with `source: github` keep the licence of their repository, stated in `license` and `provenance`.
