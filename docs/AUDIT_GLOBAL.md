# Audit Global du Projet — AutoDoc AI (Partie 1 + Partie 2)

**Équipe :**
- **Partie 1 (Backend & IA) :** Mohammed Haitham Msika
- **Partie 2 (Dataset, Frontend Streamlit & Évaluation) :** Zakaria El Aimari

**Date :** 3 décembre 2026

---

## 1. Vue d'ensemble des dossiers inspectés

| Dossier / Fichier | Propriétaire | État général |
| --- | --- | --- |
| `backend/` | Haitham | Architecture modulaire FastAPI complète, 7 fichiers de tests Pytest, Dockerfile, `.env.example`, `requirements.txt`. |
| `frontend/` | Zakaria | Application Streamlit multi-pages (`1_Accueil.py` à `7_Dataset.py`), `api_client.py` aligné sur `docs/API_CONTRACT.md`. |
| `dataset/` | Zakaria | Datasets JSONL (`D1_code_docstrings`, `D2_projects`, `D3_api_openapi`, `D4_anomalies`, `D5_test`), `data_card.md`, scripts (`collect_data.py`, `clean_data.py`, `split_dataset.py`, `validate_data.py`). |
| `evaluation/` | Zakaria | Scripts d'évaluation (`evaluate_bertscore.py`, `evaluate_coverage.py`, `evaluate_discrepancies.py`, `evaluate_rouge.py`, `run_all.py`) et résultats/graphiques générés. |
| `training/` | Haitham | **NON IMPLÉMENTÉ** — Dossier absent du dépôt. |
| `docs/` | Équipe | `API_CONTRACT.md`, `rapport_audit_partie1.md`, `AUDIT_GLOBAL.md`. |
| `.github/workflows/` | Haitham | `backend-ci.yml` présent. |
| `docker-compose.yml` | Haitham | Présent (service `backend` configuré). |

---

## 2. Statut détaillé par fonctionnalité

| Fonctionnalité | Statut | Observations |
| --- | --- | --- |
| 1. Importation ZIP / GitHub / Dossier local (`POST /api/projects/import`) | **FONCTIONNELLE MAIS À AMÉLIORER** | Implémentée dans `backend/app/api/routes.py` et connectée à `frontend/api_client.py`. Manque des tests automatisés dédiés pour Zip Slip et upload ZIP. |
| 2. Exploration de l'arborescence (`file_scanner.py`) | **TERMINÉE ET TESTÉE** | Parcours récursif, exclusions (`.git`, `.venv`, `__pycache__`, etc.), détection de langages. |
| 3. Analyse statique Python AST (`ast_analyzer.py`, `code_extractor.py`) | **TERMINÉE ET TESTÉE** | Extraction sans exécution des fonctions, classes, méthodes, types, décorateurs, docstrings et erreurs de syntaxe. |
| 4. Détection des endpoints FastAPI & Flask (`endpoint_detector.py`) | **TERMINÉE ET TESTÉE** | Détection des routes, méthodes HTTP, paramètres de chemin/requête, modèles Pydantic. |
| 5. Générateurs Markdown, README, OpenAPI 3.0.3, Mermaid | **TERMINÉE ET TESTÉE** | Génération réelle basée sur l'AST, validation OpenAPI intégrée, export JSON/YAML. |
| 6. Agent intelligent LLM (`llm_agent.py`) | **PARTIELLEMENT IMPLÉMENTÉE** | Mode déterministe (`none`) et `ollama` fonctionnels avec Pydantic ; fournisseur `openai` non implémenté. |
| 7. Détection des écarts code/doc (`diff_detector.py`) | **PARTIELLEMENT IMPLÉMENTÉE** | Détecte `missing` et `obsolete` ; catégories `coherent` et `incorrect` à ajouter. |
| 8. Système RAG (`retriever.py`) | **PARTIELLEMENT IMPLÉMENTÉE** | Recherche lexicale par passages avec numéros de lignes et citations ; **ChromaDB et embeddings absents**. |
| 9. Frontend Streamlit (`frontend/`) | **TERMINÉE ET TESTÉE** (intégration à vérifier en live) | 7 pages + `AutoDocAPIClient` conforme à `docs/API_CONTRACT.md`. |
| 10. Dataset & Évaluation (`dataset/`, `evaluation/`) | **TERMINÉE ET TESTÉE** | D1 à D5 présents, scripts de nettoyage/validation/split et métriques ROUGE/BERTScore/Coverage présents. |
| 11. Pipeline de fine-tuning (`training/`) | **NON IMPLÉMENTÉE** | Dossier `training/` absent. |

---

## 3. Priorités de correction pour la finalisation

1. **Priorité 1 (Backend — Tests & Sécurité) :** Ajouter des tests automatisés pour l'upload ZIP sécurisé (protection Zip Slip), les erreurs `400`/`404` et le RAG sans réponse.
2. **Priorité 2 (Backend — Diff Detector) :** Ajouter les catégories `coherent` et `incorrect` dans `backend/app/detector/diff_detector.py`.
3. **Priorité 3 (Intégration Docker) :** Ajouter le service `frontend` (Streamlit) dans `docker-compose.yml` pour permettre le lancement unifié `docker compose up`.
4. **Priorité 4 (Fine-tuning `training/`) :** Créer si nécessaire le squelette du pipeline d'entraînement/évaluation sur `dataset/` (sans lancer d'entraînement GPU coûteux sans accord).
