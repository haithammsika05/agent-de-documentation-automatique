# DocuAgent AI

Generates technical documentation (Markdown, README, OpenAPI JSON/YAML, architecture) from a source project uploaded as a ZIP file, and detects drift between code and documentation. Static analysis (AST and Tree-sitter) is the source of truth; an LLM served by Ollama (Qwen2.5-Coder) only writes the descriptions. Imported code is **never executed**.

## Stack
- **Backend:** FastAPI, SQLite/SQLAlchemy, Pydantic (`backend/`)
- **Frontend:** React, Vite, TypeScript, Tailwind, Recharts, React Flow (`frontend/`, 13 pages)
- **Dataset:** DocuAgent-CodeDoc pipeline (`dataset/`)
- **Fine-tuning:** LoRA/QLoRA with Unsloth or PEFT (`training/`)

## Quick start (Windows, PowerShell)
```powershell
python -m venv .venv; .\.venv\Scripts\pip install -r backend\requirements.txt
```
```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --port 8000
```
```powershell
npm --prefix frontend install; npm --prefix frontend run dev
```
Then open http://localhost:5173. For LLM generation, install Ollama and run `ollama pull qwen2.5-coder:7b`. Static mode works without Ollama.

You can also use `scripts\setup.ps1` and then `scripts\start.ps1`, or Docker with `docker compose up --build` (frontend at http://localhost:8080).

## Documentation
- [Windows installation](documentation/installation-windows.md)
- [User guide](documentation/user-guide.md)
- [Architecture](documentation/architecture.md)
- [Dataset](documentation/dataset.md)
- [Evaluation](documentation/evaluation.md)

## Tests
```powershell
.\.venv\Scripts\python -m pytest
```

## Honest status
- **Dataset:** 1,214 verified examples. This is **below the 1,500 target**; see `dataset/reports/quality_report.md`.
- **Fine-tuning:** no fine-tuning has been run. This machine has no CUDA GPU, so the scripts refuse to start and only `--dry-run` works here.
- **Evaluation:** only the static baseline is measured. The Ollama base and fine-tuned modes are reported as `not_run` while their models are unavailable.
