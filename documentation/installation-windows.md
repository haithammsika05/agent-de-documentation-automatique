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

## 3. Model
Documentation is written by DocGen, the Transformer trained from scratch in this project (`models/docgen/`), loaded
by the backend (no external API). Train it with the commands of section 6 (see [docgen-pipeline.md](docgen-pipeline.md)).
The mode (`docgen` or `static`) is chosen in **Settings** or **Modèle IA entraîné**.

## 4. Tests
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1
```

## 5. Docker (alternative)
```powershell
docker compose up --build
```
The frontend is then at http://localhost:8080.

## 6. DocGen dataset and training (CPU works, a GPU is much faster)
```powershell
.\.venv\Scripts\pip install -r training\requirements-training.txt
```
```powershell
.\.venv\Scripts\python -m training.scripts.download_dataset
```
```powershell
.\.venv\Scripts\python -m training.docgen.prepare
```
```powershell
.\.venv\Scripts\python -m training.docgen.train
```
```powershell
.\.venv\Scripts\python -m training.docgen.evaluate
```
The raw datasets (about 700 MB) are downloaded once. See [docgen-pipeline.md](docgen-pipeline.md).
