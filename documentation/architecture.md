# Architecture

```
frontend (React/Vite, :5173) --/api--> backend (FastAPI, :8000) --HTTP--> Ollama (:11434, optional)
                                           |
                                           +-- SQLite (backend/data/docuagent.db) + extracted projects
                                           +-- dataset/   (DocuAgent-CodeDoc pipeline)
                                           +-- training/  (LoRA/QLoRA scripts, status.json)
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
| `services/` | `project_service`, `documentation_service` (generate, preview diff, apply with backup), `drift_detector`, `watcher` (Watchdog), `ollama_service`, `llm_documenter`, `dataset_service`, `training_service`, `evaluation_service`, `history` |
| `routes/` | REST API: projects, documentation, drift, llm, dataset, training, evaluation, system |

## Generation modes
- `static`: templates filled from the analysis. Deterministic, needs no LLM.
- `ollama`: the base model (default `qwen2.5-coder:7b`) writes the descriptions as JSON. The output is validated, retried once, and falls back to static on failure.
- `finetuned`: the same, using the `docuagent-coder` model. It only exists after a real training run and export.

## Drift detection
Code facts are compared with the docstrings, README and OpenAPI: undocumented elements, obsolete or missing parameters, type and return mismatches, removed or missing endpoints, HTTP method mismatches, outdated README references, and signature changes between two analyses. The watcher re-analyses a project when its files change.

## Frontend (`frontend/src`)
There are 13 pages under `pages/`. `lib/api.ts` is a typed API client, `lib/project-context.tsx` holds the selected project, and `components/ui/` contains the UI primitives. Every number shown comes from the backend; there are no mock values.
