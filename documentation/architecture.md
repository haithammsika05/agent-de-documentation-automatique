# Architecture

```
frontend (React/Vite, :5173) --/api--> backend (FastAPI, :8000)   (no external LLM API)
                                           |
                                           +-- SQLite (backend/data/docuagent.db) + extracted projects
                                           +-- DocGen, loaded in-process (PyTorch):
                                           |     models/docgen/     Transformer trained from scratch (model.pt + tokenizer.json)
                                           +-- training/  config.yaml + scripts/download_dataset (raw CodeSearchNet)
                                           |              docgen/  prepare, train, evaluate, inference
                                           +-- data/      raw/ (CodeSearchNet, AST corpus, Code2Doc) and docgen/ (JSONL corpus)
                                           +-- reports/   docgen_dataset_report.md, docgen_training_*.csv/json, docgen_evaluation.json
```

## Core principle
Static analysis is the source of truth. Signatures, parameters, types, exceptions, endpoints and dependencies always come from the parser. The LLM only writes the natural-language descriptions, and any symbol it names that does not exist in the code is rejected. Imported code is extracted and read, **never executed**.

## Backend (`backend/app`)
| Package | Role |
|---|---|
| `core/` | Settings (`config.py`); safe ZIP extraction (`security.py`), which rejects Zip Slip, absolute paths, symlinks and zip bombs |
| `database/` | SQLAlchemy models: projects, analyses, documents, drift reports, LLM runs, history, settings |
| `analyzers/` | `python_analyzer` (stdlib `ast`), `treesitter_analyzer` (JS/TS/Java), `api_analyzer` (FastAPI, Flask, Django, Express, Spring Boot), `dependency_analyzer`, `scanner`, orchestrated by `engine.CodeAnalyzer` |
| `generators/` | Markdown (functions, classes, modules, endpoints), README (with merge markers), OpenAPI 3.0.3 JSON/YAML with validation, architecture (Mermaid and graph), docstring parsing |
| `services/` | `project_service`, `documentation_service` (generate, preview diff, apply with backup), `drift_detector`, `watcher` (Watchdog), `llm_documenter` (`DocGenDocumenter`, with the grounding check), `local_model_service` (loads DocGen once), `history` |
| `routes/` | REST API: projects, documentation, drift, llm, system |

## Generation modes
- `docgen` (default): DocGen, the encoder-decoder Transformer trained from scratch in `training/docgen/` (no pretrained weights). It writes the summary and the Args / Returns / Raises descriptions of Python functions, methods and
  classes from the code plus its AST metadata; parameters or exceptions it names that are not in the analysed code
  are discarded and reported. See [docgen-pipeline.md](docgen-pipeline.md).
- `static`: templates filled from the analysis. Deterministic, needs no model.

DocGen is trained on object-level documentation. Parameters, types, returns, endpoints and the README structure stay
produced by the AST pipeline; READMEs, module pages and architecture documents are assembled by the generators from
the descriptions DocGen wrote.

## Drift detection
Code facts are compared with the docstrings, README and OpenAPI: undocumented elements, obsolete or missing parameters, type and return mismatches, removed or missing endpoints, HTTP method mismatches, outdated README references, and signature changes between two analyses. The watcher re-analyses a project when its files change.

## Frontend (`frontend/src`)
There are 10 pages under `pages/`, including **Modèle IA entraîné** (`/assistant`: DocGen status, default generation mode, playground, run log). Dataset preparation, training and evaluation run from the command line (`training/docgen/`). `lib/api.ts` is a typed API client, `lib/project-context.tsx` holds the selected project, and `components/ui/` contains the UI primitives. Every number shown comes from the backend; there are no mock values.
