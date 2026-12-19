# Architecture

```
frontend (React/Vite, :5173) --/api--> backend (FastAPI, :8000)   (no Ollama, no external LLM API)
                                           |
                                           +-- SQLite (backend/data/docuagent.db) + extracted projects
                                           +-- local models (transformers + PEFT, in-process):
                                           |     models/base/       Qwen2.5-Coder-0.5B-Instruct (never modified)
                                           |     models/finetuned/  LoRA adapter (CodeSearchNet-Python), promoted after validation
                                           |     models/docgen/     DocGen Transformer trained from scratch (model.pt + tokenizer.json)
                                           +-- training/  config.yaml + scripts: download_dataset, preprocess,
                                           |              train, validate, evaluate, summarizer
                                           |              docgen/  prepare, train, evaluate, inference (from-scratch model)
                                           +-- data/      raw/ (CodeSearchNet, AST corpus, Code2Doc), processed/ (LoRA) and docgen/ (JSONL)
                                           +-- reports/   dataset_statistics.json, training_*.csv/json, evaluation_*.csv/json/md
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
| `services/` | `project_service`, `documentation_service` (generate, preview diff, apply with backup), `drift_detector`, `watcher` (Watchdog), `llm_documenter` (`LocalDocumenter` for the local Qwen models, `DocGenDocumenter` for DocGen), `local_model_service`, `dataset_service`, `training_service`, `evaluation_service`, `history` |
| `routes/` | REST API: projects, documentation, drift, llm, dataset, training, evaluation, system |

## Generation modes
- `static`: templates filled from the analysis. Deterministic, needs no LLM.
- `local_base`: the local Qwen2.5-Coder-0.5B-Instruct, original weights, writes one-sentence descriptions.
- `finetuned`: the same model + the LoRA adapter fine-tuned on CodeSearchNet-Python (`models/finetuned`). It is only
  offered once a run has been validated and promoted.
- `docgen` (default): DocGen, the encoder-decoder Transformer trained from scratch in `training/docgen/` (no pretrained weights). It writes the summary and the Args / Returns / Raises descriptions of Python functions, methods and
  classes from the code plus its AST metadata; parameters or exceptions it names that are not in the analysed code
  are discarded and reported. See [docgen-pipeline.md](docgen-pipeline.md).

The local models were trained on *function code → one-sentence description*. In DocuMind they describe functions,
methods, classes (responsibility + up to 6 methods), Python modules and endpoint handlers. Parameters, types,
returns, endpoints and the README structure stay produced by the AST pipeline; the README project description is
composed from the module descriptions the model wrote. Fine-tuning on function-level data does not teach the model
to write a full README, so it is not asked to. The same holds for DocGen: it is trained on object-level documentation,
and READMEs, module pages and architecture documents are assembled by the generators from its descriptions.

## Drift detection
Code facts are compared with the docstrings, README and OpenAPI: undocumented elements, obsolete or missing parameters, type and return mismatches, removed or missing endpoints, HTTP method mismatches, outdated README references, and signature changes between two analyses. The watcher re-analyses a project when its files change.

## Frontend (`frontend/src`)
There are 11 pages under `pages/`, including **Dataset & Entraînement** (`/training`: dataset status, download/preprocessing, training controls, progress, loss curves, model status and selection, evaluation table). `lib/api.ts` is a typed API client, `lib/project-context.tsx` holds the selected project, and `components/ui/` contains the UI primitives. Every number shown comes from the backend; there are no mock values.
