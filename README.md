# AutoDoc AI — Agent intelligent de documentation automatique

**Équipe :**
- **Partie 1 (Backend, AST, Génération, RAG, Diff, Docker & CI) :** Mohammed Haitham Msika (`@haithammsika05`)
- **Partie 2 (Dataset D1–D5, Frontend Streamlit & Évaluation) :** Zakaria El Aimari (`@elaimarizakaria36-png`)

---

## Présentation

**AutoDoc AI** analyse statiquement un projet logiciel Python (sans jamais exécuter le code importé) via **Python AST**, détecte les endpoints **FastAPI** et **Flask**, génère automatiquement la documentation technique (`README.md`, `modules.md`, `openapi.yaml` / `openapi.json`, diagramme d'architecture **Mermaid**), détecte les écarts entre le code et la documentation existante (`coherent`, `missing`, `incorrect`, `obsolete`) et permet de poser des questions sur le projet via un système **RAG**.

---

## Architecture du dépôt

```text
.
├── backend/                # API FastAPI, analyseurs AST/Endpoints, générateurs, RAG, Diff Detector & tests Pytest
├── frontend/               # Interface utilisateur Streamlit multi-pages (7 pages)
├── dataset/                # Jeux de données JSONL (D1 à D5), scripts de nettoyage/validation/split & Data Card
├── evaluation/             # Évaluation ROUGE, BERTScore, couverture & métriques d'écarts
├── docs/                   # Contrat d'intégration API_CONTRACT.md et rapports d'audit
├── .github/workflows/      # Intégration continue GitHub Actions (backend-ci.yml)
└── docker-compose.yml      # Orchestration Backend (8000) + Frontend (8501)
```

---

## Lancement local (Windows PowerShell)

### 1. Démarrer le Backend FastAPI (`http://localhost:8000`)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger UI : http://localhost:8000/docs
- Healthcheck : http://localhost:8000/health

### 2. Démarrer le Frontend Streamlit (`http://localhost:8501`)
```powershell
cd frontend
$env:BACKEND_URL="http://localhost:8000"
python -m streamlit run app.py --server.port=8501
```

---

## Lancement avec Docker Compose

```powershell
docker compose up --build
```

---

## Tests automatisés

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
