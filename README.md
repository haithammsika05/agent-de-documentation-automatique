# DocuAgent AI (DocuMind)

Generates technical documentation (Markdown, README, OpenAPI JSON/YAML, architecture) from a source project uploaded as a ZIP file, and detects drift between code and documentation. Static analysis (AST and Tree-sitter) is the source of truth; an LLM only writes the descriptions. Imported code is **never executed**.

The description writer can be: Qwen2.5-Coder 7B served by Ollama, or a local **Qwen2.5-Coder-0.5B-Instruct fine-tuned with LoRA on [CodeSearchNet-Python](https://huggingface.co/datasets/khemprogrammer/code-search-net-python)** (Python code → one-sentence description).

## Stack
- **Backend:** FastAPI, SQLite/SQLAlchemy, Pydantic (`backend/`)
- **Frontend:** React, Vite, TypeScript, Tailwind, Recharts, React Flow (`frontend/`, 11 pages incl. *Dataset & Entraînement*)
- **Dataset:** `khemprogrammer/code-search-net-python` (download, cleaning, split: `training/scripts/`, data in `data/`)
- **Fine-tuning:** Hugging Face Transformers + PEFT LoRA, CPU or CUDA (`training/`, models in `models/`, reports in `reports/`)

## Quick start (Windows, PowerShell)
```powershell
python -m venv .venv; .\.venv\Scripts\pip install -r backend\requirements.txt -r training\requirements-training.txt
```
```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --port 8000
```
```powershell
npm --prefix frontend install; npm --prefix frontend run dev
```
Then open http://localhost:5173. Static mode works without any model. For the Ollama mode, install Ollama and run `ollama pull qwen2.5-coder:7b`.

You can also use `scripts\setup.ps1` and then `scripts\start.ps1`, or Docker with `docker compose up --build` (frontend at http://localhost:8080).

## Dataset and fine-tuning pipeline
Each step is cached: running it again does nothing unless its inputs changed.
```powershell
.\.venv\Scripts\python -m training.scripts.download_dataset
```
```powershell
.\.venv\Scripts\python -m training.scripts.preprocess
```
```powershell
.\.venv\Scripts\python -m training.scripts.train --dry-run
```
```powershell
.\.venv\Scripts\python -m training.scripts.train
```
```powershell
.\.venv\Scripts\python -m training.scripts.evaluate
```
1. **Download** (once, ~600 MB) to `data/raw/`, validated, with retries and resume.
2. **Preprocess**: docstrings removed from the code input, summaries cleaned, invalid / oversized / duplicate rows removed, split by the dataset's `partition` column → `data/processed/{train,validation,test}.parquet` and `reports/dataset_statistics.json`.
3. **Train**: LoRA on Qwen2.5-Coder-0.5B-Instruct (`training/config.yaml`: number of samples, epochs, learning rate…; `--max-samples N`, `--epochs N`, `--full`). Checkpoints in `training/checkpoints/<run>/`, live status in `training/logs/status.json`.
4. **Validate**: the adapter is promoted to `models/finetuned/` only if its validation loss beats the original model; the base model in `models/base/` is never modified.
5. **Evaluate**: original vs fine-tuned on the same unseen test samples (ROUGE-L, BLEU-4, exact match, validation loss, inference time) → `reports/evaluation_results.csv`.

Then choose the `finetuned` (or `local_base`) generation mode in *Paramètres*, *Documentation générée* or *Dataset & Entraînement*.

## Documentation
- [Windows installation](documentation/installation-windows.md)
- [User guide](documentation/user-guide.md)
- [Architecture](documentation/architecture.md)
- [Dataset](documentation/dataset.md)
- [Fine-tuning](documentation/training.md)
- [Evaluation](documentation/evaluation.md)

## Tests
```powershell
.\.venv\Scripts\python -m pytest
```

## Honest status
See the *Honest status* section at the end of [documentation/evaluation.md](documentation/evaluation.md) for the measured results of the last training and evaluation run.
