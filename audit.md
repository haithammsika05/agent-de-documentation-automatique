# Audit Technique Complet — AutoDoc AI

**Date de l'audit :** 5 décembre 2026  
**Périmètre inspecté :** Ensemble du dépôt (`backend/`, `frontend/`, `dataset/`, `evaluation/`, `docs/`, `.github/`, `docker-compose.yml`, `README.md`)  
**Objectif :** Évaluer l'existant sans réécrire le projet, identifier les écarts par rapport à la cible, relever les bugs/code mort/risques et proposer un plan d'évolution incrémental par priorité.

---

## 1. Stack technique, structure et état de l'existant

### 1.1 Stack technique observée
- **Langage & Runtime :** Python `3.11` (`.venv/` racine et `backend/.venv/`).
- **Backend (`backend/requirements.txt`) :**
  - `fastapi==0.115.5`, `uvicorn[standard]==0.32.1`, `pydantic==2.10.2`, `pydantic-settings==2.6.1`
  - `httpx==0.28.0`, `pyyaml==6.0.4`, `python-dotenv==1.0.1`, `python-multipart==0.0.18`, `pytest==8.3.4`
- **Frontend & Évaluation (`frontend/requirements.txt`) :**
  - `streamlit>=1.39.0` (installé `1.68.0` dans `.venv`), `pandas>=2.2.0`, `requests>=2.32.0`, `matplotlib>=3.9.0`, `pyyaml>=6.0.2`, `python-dotenv>=1.0.1`
  - `scikit-learn>=1.5.0`, `rouge-score>=0.1.2`, `bert-score>=0.3.13`, `pytest>=8.3.4`
- **LLM local disponible sur la machine :** Binaire `ollama.exe` présent (`C:\Users\PC\AppData\Local\Programs\Ollama\ollama.exe`), `git` et `docker` installés.
- **Analyse statique actuelle :** Bibliothèque standard Python `ast` uniquement (`tree-sitter` absent).

### 1.2 Structure du dépôt
```text
.
├── .github/workflows/backend-ci.yml   # CI GitHub Actions (pytest backend uniquement)
├── .gitignore
├── docker-compose.yml                 # Services backend (8000) + frontend (8501)
├── README.md                          # Documentation racine du projet
├── backend/
│   ├── app/
│   │   ├── main.py                    # Application FastAPI + CORS
│   │   ├── api/routes.py              # 7 routes REST (/health, import, analyze, info, doc, discrepancies, ask)
│   │   ├── core/config.py             # Settings Pydantic (non utilisé)
│   │   ├── models/schemas.py          # Schémas Pydantic requête/réponse
│   │   ├── analyzer/                  # file_scanner.py, ast_analyzer.py, code_extractor.py, endpoint_detector.py
│   │   ├── detector/diff_detector.py  # Détection d'écarts README vs code AST
│   │   ├── generator/                 # llm_agent.py, markdown_generator.py, readme_generator.py, openapi_generator.py, architecture_generator.py
│   │   ├── incremental/               # file_hasher.py, change_detector.py (non branchés)
│   │   ├── rag/retriever.py           # RAG lexical par découpage en blocs de 25 lignes
│   │   └── services/analysis_service.py # Orchestration du pipeline & sauvegarde disque
│   ├── examples/sample_python_project/ # Projet Python de démonstration (contient 2 variantes superposées)
│   ├── output/                        # Sorties générées + _imports/ (non suivis dans Git)
│   ├── tests/                         # 8 fichiers de tests Pytest (16 tests au total)
│   ├── .env.example
│   ├── Dockerfile
│   └── requirements.txt
├── dataset/
│   ├── D1_code_docstrings/data.jsonl  # 182 exemples
│   ├── D2_projects/projects.jsonl     # 15 projets
│   ├── D3_api_openapi/api.jsonl       # 40 endpoints
│   ├── D4_anomalies/anomalies.jsonl   # 80 cas (coherent/missing/obsolete/incorrect)
│   ├── D5_test/test.jsonl             # 52 cas holdout test
│   ├── scripts/                       # collect_data.py, clean_data.py, split_dataset.py, validate_data.py
│   ├── data_card.md
│   └── dataset_statistics.json
├── evaluation/
│   ├── evaluate_rouge.py
│   ├── evaluate_bertscore.py
│   ├── evaluate_coverage.py
│   ├── evaluate_discrepancies.py
│   ├── run_all.py
│   ├── results/                       # JSON et PNG pré-calculés (4 évaluations)
│   └── reports/                       # Vide (.gitkeep uniquement)
├── frontend/
│   ├── app.py                         # Point d'entrée Streamlit
│   ├── api_client.py                  # Client HTTP AutoDocAPIClient
│   ├── components/                    # backend_bridge.py, data_loader.py, i18n.py, state.py, ui.py
│   └── pages/                         # 12 pages (1_Accueil.py .. 12_Parametres.py)
└── docs/                              # API_CONTRACT.md, AUDIT_GLOBAL.md, rapport_audit_partie1.md, etc.
```
*Note : le dossier `training/` demandé dans la cible n'existe pas encore.*

### 1.3 Ce qui fonctionne déjà (vérifié par exécution réelle)
1. **Analyse statique Python sans exécution :**
   - `file_scanner.py` parcourt l'arborescence, exclut `.git`, `venv`, `.venv`, `__pycache__`, `node_modules`, `dist`, `build`, détecte les langages par extension et génère l'arbre textuel.
   - `ast_analyzer.py` et `code_extractor.py` extraient proprement via `ast.parse` (sans jamais importer/exécuter le code) les imports, dépendances, classes, attributs, bases, décorateurs, méthodes, fonctions, paramètres, types de retour, docstrings et numéros de ligne (`start_line`/`end_line`).
   - `endpoint_detector.py` détecte les décorateurs FastAPI et Flask (méthodes HTTP, chemin, paramètres de chemin/requête, `request_body` basique, `response_type`, ligne).
2. **Génération documentaire déterministe :**
   - `markdown_generator.py` génère `modules.md` avec signatures, types et lignes.
   - `openapi_generator.py` génère une spec OpenAPI `3.0.3` (JSON et YAML).
   - `readme_generator.py` génère un `README.md` structuré à partir des métriques réelles.
   - `architecture_generator.py` génère un diagramme Mermaid `flowchart TD`.
3. **API REST FastAPI & RAG lexical :**
   - Les 7 routes de `backend/app/api/routes.py` sont en place.
   - `ProjectRAG` (`retriever.py`) découpe les fichiers pertinents en passages de 25 lignes et répond par chevauchement lexical avec citations `(file_path, start_line, end_line, excerpt)`.
   - Sur les 16 tests de `backend/tests/`, **14 tests passent** (`test_health.py` 2/2, `test_ast_analyzer.py` 3/3, `test_file_scanner.py` 3/3, `test_generators.py` 1/1, `test_diff_detector.py` 1/1, `test_incremental.py` 1/1, `test_endpoint_detector.py` 1/2, `test_api.py` 2/3).
4. **Pipeline Dataset D1–D5 :**
   - L'exécution de `python -m dataset.scripts.validate_data --no-write-stats` retourne `"valid": true`, `"errors": []` sur 369 enregistrements validés (`D1`: 182, `D2`: 15, `D3`: 40, `D4`: 80, `D5`: 52).
   - `python -m dataset.scripts.split_dataset` confirme 0 fuite de dépôt entre `train`, `validation` et `test`.
5. **Évaluation existante :**
   - Les 4 scripts (`evaluate_rouge.py`, `evaluate_bertscore.py`, `evaluate_coverage.py`, `evaluate_discrepancies.py`) sont fonctionnels et ont déjà produit des résultats dans `evaluation/results/`.
6. **Frontend Streamlit :**
   - Architecture multipage propre (`app.py`, `api_client.py`, `components/`, pages `1` à `7` et `10` à `12` fonctionnelles hors bugs listés ci-dessous), bilingue FR/EN sur les pages 1–7, rendu Mermaid intégré (`render_mermaid_from_markdown`).

---

## 2. Tableau de conformité à la cible

| Exigence | État | Fichiers concernés | Observations détaillées |
| :--- | :--- | :--- | :--- |
| **1. Analyser un projet (local ou GitHub) : arborescence, code, signatures, docstrings, commentaires (`ast` Python, `tree-sitter` JS/TS)** | **Partiel** | `backend/app/analyzer/file_scanner.py`, `ast_analyzer.py`, `code_extractor.py`, `backend/app/api/routes.py`, `backend/requirements.txt` | Dossier local, URL GitHub et ZIP supportés ; arborescence + AST Python (signatures, docstrings, lignes) fonctionnent sans exécution. **Absent :** extraction des **commentaires** Python (`tokenize`), analyse **JS/TS via `tree-sitter`**, et détection endpoints JS/TS (Express/Fastify/Next). |
| **2. Générer la documentation des modules** | **Partiel** | `backend/app/generator/markdown_generator.py`, `llm_agent.py` | `modules.md` est généré uniquement pour les fichiers Python. L'appel LLM se limite à un résumé de 2 phrases sans citations de lignes ni validation anti-hallucination, et ignore les modules JS/TS. |
| **3. Produire les descriptions des API en OpenAPI 3 valide (endpoints, paramètres, réponses)** | **Partiel** | `backend/app/analyzer/endpoint_detector.py`, `backend/app/generator/openapi_generator.py` | Détecte FastAPI/Flask et génère du OpenAPI `3.0.3` JSON/YAML. **Lacunes :** `pydantic_models` n'est jamais passé dans `detect_project_endpoints()`, tous les paramètres ont `"type": "string"` codé en dur, `components.schemas` et codes d'erreur HTTP absents, `APIRouter(prefix=...)` / `Blueprint(url_prefix=...)` ignorés, pas de validation stricte OpenAPI 3 ni de boucle **retry** LLM. |
| **4. Créer ou mettre à jour le `README.md`** | **Partiel** | `backend/app/generator/readme_generator.py` | Crée un template statique à partir de zéro (`generate_readme`). **Absent :** lecture/mise à jour intelligente d'un `README.md` existant (préservation du contexte + enrichissement LLM sourcé) et comparaison avant/après avec diff. |
| **5. Expliquer l'architecture avec un diagramme Mermaid** | **Partiel** | `backend/app/generator/architecture_generator.py` | Produit uniquement un graphe en étoile (`PROJ --> M0..M14` et `API --> EP0..EP9`, tronqué à 15 modules / 10 endpoints). Ne montre ni les dépendances réelles entre modules (imports internes) ni les couches applicatives, et n'inclut pas d'explication architecturale sourcée. |
| **6. Détecter les écarts entre code et documentation existante** | **Partiel** | `backend/app/detector/diff_detector.py` | Détecte `coherent`, `missing`, `obsolete`, `incorrect` uniquement via comparaison basique du `README.md` (regex HTTP + docstrings de fonctions top-level manquantes). Ignore les classes/méthodes, les paramètres modifiés dans les signatures, les contradictions sémantiques, et échoue sur les routes Flask `<param>`. Score actuel sur D5 : **Macro F1 = 0.375** (0.0 sur `obsolete` et `incorrect`). |
| **7. Mode incrémental : ne retraiter que les fichiers modifiés (`git diff`), utilisable en CLI et en GitHub Action** | **Partiel** | `backend/app/incremental/file_hasher.py`, `change_detector.py`, `.github/workflows/backend-ci.yml` | `file_hasher.py` et `change_detector.py` existent mais sont du **code mort** (jamais appelés). Aucune intégration `git diff`, **aucune CLI** et **aucune GitHub Action** de mise à jour documentaire incrémentale. |
| **Règle anti-hallucination (citations fichier+ligne, OpenAPI validé + retry, jamais exécuter le code)** | **Partiel** | `ast_analyzer.py`, `llm_agent.py`, `openapi_generator.py`, `rag/retriever.py` | Le code analysé n'est jamais exécuté (**fait**). Le RAG cite fichier/ligne (**fait** en lexical). **Absent :** contraintes strictes de citations fichier/ligne dans les prompts & vérificateur post-LLM des symboles cités, validateur OpenAPI 3 strict + mécanisme de retry automatique en cas d'échec. |
| **LLM LOCAL (Ollama via `.env` configurable, option par défaut sans casser l'existant)** | **Partiel** | `backend/app/generator/llm_agent.py`, `backend/app/core/config.py`, `backend/.env.example` | `LLMAgent` supporte `none`, `ollama` et `openai`, mais **`LLM_PROVIDER` vaut `"none"` par défaut** au lieu de `"ollama"`. `.env.example` et `config.py` ne déclarent pas les variables Ollama/LLM (`LLM_PROVIDER`, `OLLAMA_URL`, `LLM_MODEL`), et l'URL par défaut pointe sur `/api/generate` au lieu de l'URL de base configurable. |
| **Dataset : dépôts open source listés dans `repos.yaml`** | **Absent** | `dataset/scripts/collect_data.py` | La liste des 15 dépôts (`REPO_SPECS`) est codée en dur dans `collect_data.py` ; aucun fichier `dataset/repos.yaml`. |
| **Dataset : nettoyage (doublons, code minifié, secrets, données personnelles)** | **Partiel** | `dataset/scripts/clean_data.py` | Déduplication SHA-256, filtre de licences et masquage de 6 motifs de secrets implémentés. **Absent :** détection/filtrage du **code minifié** et anonymisation/filtrage des **données personnelles (PII)** (emails, IPs, téléphones). |
| **Dataset : extraction AST + paires `(instruction, input, output)` via Ollama "professeur" + filtre qualité** | **Partiel** | `dataset/scripts/collect_data.py`, `validate_data.py` | Extraction AST Python présente. **Absent :** génération de paires `(instruction, input, output)` avec Ollama « professeur », filtre qualité vérifiant la validité OpenAPI sur D3 et l'existence des symboles cités dans le code source. |
| **Dataset : écarts annotés, export JSONL, split par projet (70/15/15), data card et statistiques** | **Fait** (à compléter pour SFT) | `dataset/D1..D5`, `split_dataset.py`, `data_card.md`, `dataset_statistics.json` | 369 exemples JSONL, 4 classes d'écarts dans D4 (`coherent`/`missing`/`obsolete`/`incorrect`), split par dépôt sans fuite (~65/17.7/17.4 % + D5), `data_card.md` et `dataset_statistics.json` présents. Manque l'export `train.jsonl` / `val.jsonl` / `test.jsonl` au format instruction SFT. |
| **Training (`training/`) : fine-tuning LoRA (Unsloth/PEFT), export GGUF, `Modelfile` (`ollama create`) + README** | **Absent** | *(dossier `training/` inexistant)*, `README.md` | Aucun script d'entraînement LoRA, aucun export GGUF, aucun `Modelfile`. Le `README.md` racine ne précise pas la séparation Unsloth/PEFT (entraînement) vs Ollama (exécution). |
| **Évaluation (`evaluation/`) : comparaison base vs affiné (validité OpenAPI, ROUGE-L, BERTScore, fidélité au code, F1 écarts) + rapport Markdown** | **Partiel** | `evaluation/evaluate_*.py`, `run_all.py`, `evaluation/reports/` | ROUGE-L, BERTScore, couverture et F1 écarts existent mais comparent `deterministic_ast` vs `ollama_qwen2.5_3b` (pas modèle de base vs modèle affiné). **Absent :** métrique de **validité OpenAPI**, métrique de **fidélité au code** (anti-hallucination), évaluation comparative base vs fine-tuné sur les 5 axes, et `evaluation/reports/final_report.md` non généré (`reports/` vide). |
| **Interface Streamlit : thème clair/sombre, sidebar, progression, Analyse, Résultats (Doc, Swagger, README diff, Mermaid), Écarts, Chat citations, Dataset (gen, stats, aperçu, download JSONL), Évaluation** | **Partiel** | `frontend/app.py`, `components/ui.py`, `pages/1..12*.py` | Sidebar et barre de progression présentes, pages Analyse, Écarts filtrables et Dashboard présentes. **Manquant/cassé :** thème clair/sombre, viewer **OpenAPI type Swagger**, **README avant/après avec diff**, page **Chat (`8_Assistant_IA.py`) crash à l'import**, génération + téléchargement JSONL sur `7_Dataset.py`, déclenchement/tableau comparatif sur `10_Evaluation.py`. |
| **Exports Markdown, HTML, PDF et OpenAPI** | **Partiel** | `frontend/pages/4_Documentation.py`, `5_Ecarts.py`, `backend/app/generator/` | Exports Markdown (`.md`), OpenAPI (`.yaml`/`.json`), JSON et CSV présents. **Exports HTML et PDF absents.** |
| **Tests Pytest, Dockerfile, `docker-compose.yml`, README** | **Partiel** | `backend/tests/`, `backend/Dockerfile`, `docker-compose.yml`, `README.md` | 14/16 tests passent (2 échecs + 2 erreurs de collection globale). `backend/Dockerfile` n'installe pas `git`, `docker-compose.yml` n'intègre pas Ollama ni un Dockerfile frontend dédié. |

---

## 3. Bugs, code mort et risques repérés

### 3.1 Bugs critiques et fonctionnels
1. **Crash à l'exécution sur `frontend/pages/8_Assistant_IA.py` (ligne 14) :**
   - Importe `get_client` depuis `frontend.components.backend_bridge`, alors que `backend_bridge.py` (ligne 12) ne définit que `_get_client` (privé). L'ouverture de la page 8 lève immédiatement `ImportError`.
2. **2 tests Pytest backend en échec sur `sample_python_project` :**
   - `backend/tests/test_endpoint_detector.py:47` et `backend/tests/test_api.py:24` attendent `2` endpoints, mais `detect_project_endpoints` en trouve **`4`**, car `backend/examples/sample_python_project/` contient deux jeux de fichiers parallèles (`main.py` + `services/user_service.py` ET `app/main.py` + `app/services/user_service.py`).
3. **Collection Pytest polluée par `backend/output/_imports/` :**
   - Lancer `pytest` depuis `backend/` (comme le fait `.github/workflows/backend-ci.yml` et le `README.md`) explore `backend/output/_imports/...` qui contient des dépôts clonés tiers (`tests/test_limites.py`, `conftest.py`), causant **2 erreurs de collection bloquantes** (`ModuleNotFoundError: No module named 'hypothesis'` et `ImportPathMismatchError`).
4. **Conflit JSON vs `multipart/form-data` sur `POST /api/projects/import` (`backend/app/api/routes.py:69-74`) :**
   - La signature mélange `payload: Optional[ImportProjectRequest] = None` avec `File(...)` et `Form(...)`. L'inspection de `app.openapi()` confirme que FastAPI n'accepte plus que `multipart/form-data` : tout client envoyant du `application/json` (pourtant documenté dans `docs/API_CONTRACT.md` et `ImportProjectRequest`) reçoit une erreur `422 Validation Error`.
5. **Vulnérabilité de contournement Zip Slip par préfixe de chaîne (`backend/app/api/routes.py:39`) :**
   - `str(dest_path).startswith(str(target_resolved))` autoriserait un chemin frère partageant le même préfixe (ex. `.../abcd` vs `.../abc`). Il faut utiliser `dest_path.is_relative_to(target_resolved)` et rejeter les liens symboliques dans le ZIP.
6. **Bug de logique & couverture faible dans `backend/app/detector/diff_detector.py` :**
   - Ligne 81 (`elif path not in readme_text:`): si le README documente `POST /users` mais que le code expose aussi `GET /users`, `GET /users` n'est jamais signalé comme `missing` car `/users` figure déjà dans le texte du README.
   - Ligne 62 : l'expression régulière `(/[a-zA-Z0-9_/{}-]*)` tronque les paramètres Flask `<id>` (ex. `/result/<id>`).
   - Ne compare ni les classes/méthodes, ni les signatures/paramètres vs docstrings, ni les incohérences sémantiques (`obsolete` F1 = `0.00`, `incorrect` F1 = `0.00` sur D5).
7. **Bug d'évaluation de couverture (`evaluation/evaluate_coverage.py:63`) :**
   - `endpoint_detector.py:129` affecte `"docstring": ast.get_docstring(node) or "unknown"`. Or `"unknown"` est une chaîne non vide évaluée à `True` par `if ep.get("docstring"):`, faussant à la hausse le taux de couverture initiale avant AutoDoc AI.
8. **Bug de détection des modèles Pydantic et paramètres (`backend/app/analyzer/endpoint_detector.py:148`, `openapi_generator.py:39-49`) :**
   - `detect_project_endpoints()` n'extrait jamais les classes `BaseModel` du projet et appelle `detect_endpoints_in_source(source, rel_file)` sans `pydantic_models`.
   - `openapi_generator.py` force tous les paramètres `path` et `query` à `"schema": {"type": "string"}` sans mapper `int`, `float`, `bool`.
9. **Incohérences dans l'interface Streamlit (`frontend/`) :**
   - `app.py` et `1_Accueil.py` annoncent « 7 pages / 7 modules » alors que 12 pages existent (`1` à `12`).
   - Les pages `8` à `12` contournent `i18n.py` (titres français bruts passés à `setup_page(...)`) et `3_Analyse.py` duplique le chat RAG déjà dédié à `8_Assistant_IA.py`.
   - `8_Assistant_IA.py` stocke l'historique dans `rag_messages` (global à tous les projets) au lieu de le séparer par `project_id`.
   - `2_Importer_Projet.py:126` vérifie `candidate.exists()` côté frontend avant d'appeler le backend, ce qui échoue si frontend et backend sont dans des conteneurs séparés ayant des montages différents.
10. **Décalage de langue dans `evaluation/evaluate_rouge.py:96-100` :**
    - `LLMAgent.describe_module()` demande un résumé en **français** au niveau **module** (« Résume en 2 phrases en français... »), alors que la référence D5 est une docstring en **anglais** au niveau **fonction** (ce qui explique le ROUGE-L F1 bas de `0.0684` avec `qwen2.5:3b`).
11. **Perte d'état au redémarrage du backend (`backend/app/services/analysis_service.py:27-28`) :**
    - `self.projects` et `self.rags` vivent uniquement en mémoire RAM : après redémarrage d'Uvicorn, les projets déjà sauvegardés dans `backend/output/{id}` deviennent introuvables (`404`) bien qu'ils apparaissent dans `frontend/assets/analysis_history.json`.

### 3.2 Code mort et artefacts non suivis
- `backend/app/core/config.py` (`Settings`, `get_settings()`) : jamais importé dans l'application.
- `backend/app/incremental/file_hasher.py` & `change_detector.py` : non reliés à `AnalysisService`, aux routes ou à une CLI.
- `frontend/components/state.py` : clé `"rag_history"` initialisée mais jamais utilisée.
- `frontend/api_client.py` : méthode `download_document_bytes()` jamais appelée.
- `frontend/components/i18n.py` : clé `"backend_not_ready"` obsolète (référence les anciennes étapes 5/6).
- `backend/examples/sample_python_project/` : double arborescence (`main.py` + `services/` en parallèle de `app/main.py` + `app/services/`).
- Artefacts d'exécution non suivis présents sur disque : `backend/output/1696f4c7/`, `backend/output/acce538a/`, `backend/output/_imports/`, `frontend/assets/analysis_history.json`.

### 3.3 Risques identifiés
- **Infrastructure Docker :** `backend/Dockerfile` (basé sur `python:3.11-slim`) n'installe pas `git` — l'import par URL GitHub échoue donc dans Docker. `docker-compose.yml` lance `pip install -r requirements.txt` (incluant `torch` et `bert-score`) à chaque démarrage du frontend au lieu d'utiliser une image buildée, et ne configure ni l'accès à Ollama (`host.docker.internal:11434` / service dédié) ni les variables LLM.
- **Hallucination LLM :** Sans validation post-génération des identifiants/chemins/lignes ni boucle de retry OpenAPI, activer Ollama par défaut exposerait la documentation générée à des symboles inventés.
- **Portée linguistique :** Les fichiers `.js`/`.jsx`/`.ts`/`.tsx` sont scannés mais ignorés lors de l'extraction AST et de la génération documentaire, et `collect_data.py:281` classe `.ts` comme `"javascript"`.
- **Sécurité d'exécution des tests sur Windows en sandbox :** `TestClient` (Starlette/AnyIO) nécessite une boucle `socketpair()` qui bloque si les sockets locaux sont restreints ; il faudra s'assurer que le comportement de test CI/local reste rapide et isolé des timeouts réseau Ollama (timeouts explicites + mocks dans pytest).

---

## 4. Plan de modifications proposé par priorité (en attente de validation)

Chaque étape correspondra à **un commit atomique**, avec lancement et vérification de l'application/des tests après chaque étape. Aucun fichier existant ne sera supprimé sans votre accord préalable.

### Priorité 0 — Stabilisation, sécurité et correction des bugs bloquants *(Commit 1)*
- Corriger l'`ImportError` de `frontend/pages/8_Assistant_IA.py` (exposer `get_client` dans `backend_bridge.py`) et isoler l'historique RAG par `project_id`.
- Configurer `pytest.ini` / `pyproject.toml` (`norecursedirs = output .venv _imports`) pour éviter la pollution de collection Pytest par `backend/output/_imports/`.
- Aligner les tests et `sample_python_project` (après votre confirmation sur la conservation d'une seule arborescence d'exemple ou l'ajustement des assertions à 4 endpoints).
- Corriger les failles et bugs backend : `dest_path.is_relative_to(...)` + blocage des symlinks dans `_safe_extract_zip`, support simultané JSON et `multipart/form-data` sur `POST /api/projects/import`, correction de `evaluate_coverage.py` (ne plus compter `"unknown"` comme docstring), et rechargement/persistance minimaliste des métadonnées `backend/output/*/metadata.json` au démarrage.

### Priorité 1 — Client Ollama configurable par défaut, anti-hallucination & analyse statique multi-langage *(Commits 2 à 3)*
- **Commit 2 (LLM Ollama & Anti-hallucination) :**
  - Brancher `backend/app/core/config.py` (`Settings`) dans `main.py` et `llm_agent.py`.
  - Mettre `LLM_PROVIDER=ollama` par défaut (tout en gardant `openai` et `none` sans casser l'existant) avec URL configurable (`OLLAMA_BASE_URL` / `OLLAMA_URL`, `LLM_MODEL`, timeout, temperature) dans `backend/.env.example`.
  - Ajouter un client Ollama structuré (génération de docstrings/modules, OpenAPI, README, architecture, écarts, synthèse RAG) avec **règle anti-hallucination** : contexte strictement limité aux faits AST, exigence de citations `[fichier:ligne]` et vérificateur post-LLM vérifiant que les symboles/chemins cités existent dans l'AST.
- **Commit 3 (Analyse statique complète : commentaires Python + `tree-sitter` JS/TS) :**
  - Enrichir `ast_analyzer.py` avec l'extraction des commentaires Python via `tokenize` (sans exécution).
  - Ajouter un analyseur statique JS/TS basé sur `tree-sitter` (`tree-sitter-javascript`, `tree-sitter-typescript`) pour extraire fonctions, classes, méthodes, signatures, commentaires/JSDoc, imports et endpoints Express/Fastify/Router.
  - Intégrer les résultats JS/TS dans `code_extractor.py`, `endpoint_detector.py`, `markdown_generator.py` et `ProjectRAG`.

### Priorité 2 — Qualité de génération (OpenAPI validé + retry, README avant/après, Mermaid dépendance, Détection d'écarts) *(Commits 4 à 5)*
- **Commit 4 (OpenAPI strict + retry, README update, Mermaid) :**
  - Détecter les schémas Pydantic (`BaseModel`) et types réels (`integer`, `number`, `boolean`, `array`, `object`) + `APIRouter`/`Blueprint` prefixes + `components.schemas` + `openapi-spec-validator` avec **boucle de retry** Ollama si la spec OpenAPI 3 est invalide.
  - Permettre à `readme_generator.py` de **créer ou mettre à jour** un `README.md` existant en conservant le contenu existant pertinent et en retournant l'état avant/après + diff.
  - Améliorer `architecture_generator.py` pour tracer les vraies dépendances/imports entre modules, couches et endpoints (sans troncature arbitraire pénalisante) + explication architecturale sourcée.
- **Commit 5 (Détecteur d'écarts avancé) :**
  - Corriger les bugs regex/verbes HTTP dans `diff_detector.py` (`<param>` Flask, routes multi-méthodes).
  - Ajouter l'analyse des classes, méthodes, paramètres de signatures vs docstrings et vérification sémantique (déterministe + Ollama optionnel) pour améliorer drastiquement le F1 sur `obsolete` et `incorrect`.

### Priorité 3 — Mode incrémental (`git diff`), CLI et GitHub Action *(Commit 6)*
- Étendre `backend/app/incremental/` avec la détection via `git diff` (staged/working tree ou entre commits/branches) en plus des empreintes SHA-256.
- Brancher le mode incrémental dans `AnalysisService` pour ne ré-analyser et régénérer que les fichiers modifiés (avec cache d'état AST).
- Créer une CLI dédiée (ex. `backend/app/cli.py` / `python -m app.cli`) supportant projet local, URL GitHub et `--incremental` (`--base-ref`).
- Ajouter une GitHub Action dédiée (`.github/workflows/autodoc-incremental.yml`) exécutant le mode incrémental sur PR/push.

### Priorité 4 — Pipeline Dataset reproductible & `training/` LoRA + GGUF + Modelfile *(Commits 7 à 8)*
- **Commit 7 (`dataset/`) :**
  - Créer `dataset/repos.yaml` (dépôts MIT/Apache/BSD) et le charger dans `collect_data.py` (+ support JS/TS tree-sitter).
  - Enrichir `clean_data.py` : filtrage du **code minifié** (lignes longues/ratio espaces/`.min.js`) et masquage des **données personnelles (PII)**.
  - Ajouter un générateur de paires `(instruction, input, output)` s'appuyant sur un modèle Ollama « professeur » + filtre qualité (validation OpenAPI 3 sur D3 + vérification que les noms/symboles cités existent dans le code) + export `train.jsonl` / `val.jsonl` / `test.jsonl` (70/15/15 par projet) et mise à jour de `data_card.md` & `dataset_statistics.json`.
- **Commit 8 (`training/` & `README.md`) :**
  - Créer `training/train_lora.py` (Unsloth avec fallback PEFT/TRL standard), `training/export_gguf.py`, `training/Modelfile` (prêt pour `ollama create`), et documenter dans `README.md` qu'Ollama exécute le modèle et que l'entraînement se fait avec Unsloth/PEFT.

### Priorité 5 — Évaluation comparative Base vs Affiné (`evaluation/`) *(Commit 9)*
- Ajouter `evaluation/evaluate_openapi.py` (validité OpenAPI 3) et `evaluation/evaluate_faithfulness.py` (fidélité au code / absence d'hallucination de symboles).
- Adapter `evaluate_rouge.py`, `evaluate_bertscore.py`, `evaluate_discrepancies.py` et `run_all.py` pour comparer un **modèle de base** et un **modèle affiné** sur les 5 métriques (validité OpenAPI, ROUGE-L, BERTScore, fidélité au code, F1 écarts) avec génération de `evaluation/reports/final_report.md` (tableaux + graphiques PNG).

### Priorité 6 — Amélioration complète de l'interface Streamlit (`frontend/`) & Exports *(Commit 10)*
- Ajouter le sélecteur **thème clair/sombre** dynamique dans la sidebar et harmoniser `i18n.py` sur les 12 pages.
- Enrichir `4_Documentation.py` (page Résultats) :
  - Onglet **OpenAPI type Swagger** (rendu interactif Swagger UI / Redoc via composant HTML + JSON/YAML).
  - Onglet **README avant/après avec diff** (`difflib` côte-à-côte / unifié).
  - Exports complets : **Markdown**, **HTML**, **PDF** et **OpenAPI** (JSON/YAML).
- Corriger et enrichir `8_Assistant_IA.py` (citations cliquables fichier/ligne, historique par projet), `7_Dataset.py` (bouton de génération/validation, stats, aperçu, **téléchargement JSONL**), `10_Evaluation.py` (tableaux comparatifs base vs affiné + affichage du rapport Markdown et des graphiques) et `3_Analyse.py` (option mode incrémental `git diff`, choix modèle Ollama).

### Priorité 7 — Docker, CI, tests finaux et vérification bout-en-bout *(Commit 11)*
- Mettre à jour `backend/Dockerfile` (ajouter `git`), créer `frontend/Dockerfile` (alléger les dépendances runtime pour un démarrage rapide), mettre à jour `docker-compose.yml` (configuration Ollama / `host.docker.internal` + profil optionnel Ollama + healthchecks).
- Compléter la suite de tests `pytest` (commentaires, tree-sitter JS/TS, Ollama mocké, OpenAPI validation + retry, anti-hallucination, diff detector, mode incrémental, CLI, nettoyage PII/minifié, exports HTML/PDF) et exécuter l'ensemble des tests + vérifications live de l'API et de Streamlit.

---

### Points à confirmer avant de démarrer l'Étape 2
1. **Validation du plan :** Validez-vous cet ordre de priorités ?
2. **Suppression / nettoyage éventuel de fichiers :** Pour corriger les tests en échec sur `backend/examples/sample_python_project/`, souhaitez-vous :
   - supprimer le doublon `backend/examples/sample_python_project/main.py` et `services/` (pour garder `app/main.py` et `app/services/` à 2 endpoints comme attendu par les tests), **ou** conserver les deux fichiers et ajuster les tests à `4` endpoints ?
   - De même, souhaitez-vous nettoyer les sorties de test temporaires non suivies dans `backend/output/` (`1696f4c7/`, `acce538a/`, `_imports/`) ?
3. **Modèle Ollama par défaut :** Avez-vous un modèle Ollama déjà téléchargé localement à privilégier (ex. `qwen2.5-coder:7b` ou `qwen2.5:3b`) pour la configuration par défaut de `.env` ?
