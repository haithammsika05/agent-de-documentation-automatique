# Installation guide (Windows)

## Prerequisites
- Python 3.11 (`python --version`)
- Node.js 20+ (`node --version`)
- Optional: [Ollama](https://ollama.com/download) for LLM generation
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

## 3. Optional: Ollama
```powershell
ollama pull qwen2.5-coder:7b
```
Then open **Settings** (or **LLM & Ollama**) and set the generation mode to `ollama`. Without Ollama, the app runs in `static` mode: documentation is built from static analysis only.

Use `127.0.0.1` rather than `localhost` in `OLLAMA_BASE_URL`. On Windows, `localhost` can add about 2 seconds to every request.

## 4. Tests
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-tests.ps1
```

## 5. Docker (alternative)
```powershell
docker compose up --build
```
The frontend is then at http://localhost:8080. To start Ollama in a container too, run `docker compose --profile ollama up --build`, then `docker compose exec ollama ollama pull qwen2.5-coder:7b`.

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
