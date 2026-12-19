# Installation guide (Windows)

## Prerequisites
- Python 3.11 (`python --version`)
- Node.js 20+ (`node --version`)
- Optional: Docker Desktop for the container setup

## 1. Install
From the repository root, in PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```
This creates `.venv`, installs `backend/requirements.txt`, runs `npm install` in `frontend/` and copies `backend/.env.example` to `backend/.env`.

## 2. Start
```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```
This opens two windows: the backend on http://127.0.0.1:8000 (interactive API docs at `/docs`) and the frontend on http://localhost:5173. You can also start each one on its own with `scripts\start-backend.ps1` and `scripts\start-frontend.ps1`.

## 3. Models
Documentation is written by the models trained in this project, loaded by the backend (no Ollama, no external API):
`docgen` (default, Transformer trained from scratch, `models/docgen/`) and `finetuned` (Qwen2.5-Coder-0.5B + LoRA,
`models/finetuned/`). Train DocGen with `.\.venv\Scripts\python -m training.docgen.train` (see
[docgen-pipeline.md](docgen-pipeline.md)). The mode is chosen in **Settings** or **Modèles entraînés**.

## 4. Tests
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1
```

## 5. Docker (alternative)
```powershell
docker compose up --build
```
The frontend is then at http://localhost:8080.

## 6. Dataset and fine-tuning (CPU works, a GPU is much faster)
```powershell
.\.venv\Scripts\pip install -r trainingequirements-training.txt
```
```powershell
.\.venv\Scripts\python -m training.scripts.download_dataset
```
```powershell
.\.venv\Scripts\python -m training.scripts.preprocess
```
```powershell
.\.venv\Scripts\python -m training.scripts.train
```
```powershell
.\.venv\Scripts\python -m training.scripts.evaluate
```
The dataset (about 600 MB) and the base model (about 1 GB) are downloaded once. See [dataset.md](dataset.md), [training.md](training.md) and [evaluation.md](evaluation.md). The same steps can be started from the **Dataset & Entraînement** page.
