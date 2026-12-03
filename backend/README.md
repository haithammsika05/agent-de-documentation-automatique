# AutoDoc AI — Backend & Intelligence Artificielle

Backend FastAPI responsable de l'analyse statique de projets Python (AST), de la détection d'endpoints API, de la génération de documentation (Markdown, README, OpenAPI, Mermaid), de la détection d'écarts code/documentation et du système RAG.

## Lancement local (Windows PowerShell)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- **API :** http://localhost:8000
- **Healthcheck :** http://localhost:8000/health
- **Swagger UI :** http://localhost:8000/docs

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
