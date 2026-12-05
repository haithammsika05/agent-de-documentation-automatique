# AutoDoc AI — Agent intelligent de documentation automatique

**Équipe :**
- **Partie 1 (Backend, AST/tree-sitter, Génération, RAG, Diff, Mode incrémental, Training, Docker & CI) :** Mohammed Haitham Msika (`@haithammsika05`)
- **Partie 2 (Dataset D1–D5, Frontend Streamlit & Évaluation) :** Zakaria El Aimari (`@elaimarizakaria36-png`)

---

## Présentation

**AutoDoc AI** analyse statiquement un projet logiciel (dossier local, URL GitHub ou archive ZIP — sans jamais exécuter le code importé) via **Python AST** (fonctions, classes, signatures, docstrings, commentaires) et **tree-sitter** (JavaScript / TypeScript), détecte les endpoints **FastAPI**, **Flask** et **Express**, génère automatiquement la documentation technique (`README.md` avec diff avant/après, `modules.md`, `openapi.yaml` / `openapi.json` validé avec boucle de retry, diagramme d'architecture **Mermaid** en couches), détecte les écarts (`coherent`, `missing`, `incorrect`, `obsolete`) et répond aux questions sur le code via un **RAG** sourcé avec citations fichier/ligne.

> **Modèles IA (Local & Open Source) :** **Ollama** exécute le modèle LLM en inférence locale (option par défaut configurable via `backend/.env` : `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL`, `LLM_MODEL`), tandis que le fine-tuning LoRA et la préparation des poids GGUF se font hors-ligne avec **Unsloth / PEFT** dans `training/`.

---

## Architecture du dépôt

```text
.
├── backend/                # API FastAPI, AST Python, tree-sitter JS/TS, générateurs, RAG, Diff, CLI & tests Pytest
├── frontend/               # Interface Streamlit multi-pages (thème clair/sombre, Swagger, README diff, exports HTML/PDF)
├── dataset/                # repos.yaml, jeux JSONL (D1–D5 & sft/), nettoyage (minifié/PII/secrets), Data Card
├── training/               # Fine-tuning LoRA (Unsloth/PEFT), export GGUF & Modelfile pour `ollama create`
├── evaluation/             # Comparaison Base vs Affiné (OpenAPI, ROUGE-L, BERTScore, fidélité, F1 écarts) + rapport
├── docs/                   # Contrat API_CONTRACT.md et rapports d'audit
├── .github/workflows/      # CI Pytest (backend-ci.yml) & documentation incrémentale (autodoc-incremental.yml)
└── docker-compose.yml      # Orchestration Backend (8000), Frontend (8501) et profil Ollama (11434)
```

---

## Lancement local (Windows PowerShell)

### 1. Préparer la configuration Ollama (`backend/.env`)
```powershell
Copy-Item backend\.env.example backend\.env
# Optionnel : ollama pull qwen2.5-coder:7b
```
Variables principales : `LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://localhost:11434`, `LLM_MODEL=qwen2.5-coder:7b`. (Les fournisseurs `openai` et `none` restent disponibles sans casser l'existant.)

### 2. Démarrer le Backend FastAPI (`http://localhost:8000`)
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger UI : http://localhost:8000/docs
- Healthcheck : http://localhost:8000/health

### 3. Démarrer le Frontend Streamlit (`http://localhost:8501`)
```powershell
cd frontend
$env:BACKEND_URL="http://localhost:8000"
python -m streamlit run app.py --server.port=8501
```

---

## Utilisation en CLI & Mode incrémental (`git diff`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli --path examples\sample_python_project --incremental --base-ref HEAD~1 --output ..\autodoc_out
```
Une GitHub Action dédiée (`.github/workflows/autodoc-incremental.yml`) exécute automatiquement le mode incrémental à chaque `push` / `pull_request`.

---

## Dataset, Fine-tuning (Unsloth/PEFT) & Évaluation

```powershell
# 1. Valider les datasets et générer les paires SFT (instruction, input, output)
python -m dataset.scripts.generate_instruction_pairs
python -m dataset.scripts.validate_data

# 2. Entraînement LoRA (Unsloth prioritaire, fallback PEFT) & export GGUF pour Ollama
python -m training.train_lora --dry-run
python -m training.train_lora --config training/config.yaml
python -m training.export_gguf --config training/config.yaml
ollama create autodoc-coder -f training/Modelfile

# 3. Évaluation comparative (OpenAPI, ROUGE-L, BERTScore, fidélité au code, F1 écarts)
python -m evaluation.run_all
```

---

## Lancement avec Docker Compose

```powershell
# Utilise Ollama installé sur la machine hôte (host.docker.internal:11434)
docker compose up --build

# Ou lance également un conteneur Ollama dédié
docker compose --profile ollama up --build
```

---

## Tests automatisés

```powershell
# Suite backend (dans backend/.venv)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Tests UI Streamlit, Exports & Évaluation (dans .venv racine)
cd ..
.\.venv\Scripts\python.exe -m pytest backend/tests/test_exporters_and_ui.py backend/tests/test_evaluation_suite.py -v
```
