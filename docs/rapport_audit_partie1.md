# Rapport d'Audit Technique — Partie 1 (Backend & IA) — AutoDoc AI

**Responsable Partie 1 :** Mohammed Haitham Msika  
**Binôme Partie 2 (Frontend Streamlit & Dataset) :** Zakaria El Aimari  
**Date de l'audit :** 3 décembre 2026

---

## A. Résumé exécutif

Le backend **AutoDoc AI** dispose d'une architecture modulaire FastAPI complète, propre et sans code fictif pour le cœur d'analyse statique (parcours de fichiers, AST Python, détection d'endpoints FastAPI/Flask, génération Markdown/README/OpenAPI/Mermaid, détection d'écarts, RAG léger et API REST).  
Cependant, l'audit relève plusieurs **fonctionnalités avancées incomplètes ou absentes** par rapport au cahier des charges complet (ChromaDB/embeddings vectoriels pour le RAG, pipeline de fine-tuning LoRA/QLoRA, catégories `coherent` et `incorrect` dans `diff_detector.py`, fournisseur `openai` dans `llm_agent.py`, et tests dédiés de sécurité Zip Slip).

---

## B. Architecture — État de chaque module

| Module | Fichier(s) | État | Observations |
| --- | --- | --- | --- |
| **Core & Config** | `backend/app/core/config.py`, `backend/app/main.py` | Implémenté | Configuration Pydantic Settings + CORS pour Streamlit (`localhost:8501`). |
| **File Scanner** | `backend/app/analyzer/file_scanner.py` | Implémenté | Parcours récursif, exclusions (`.git`, `.venv`, `__pycache__`, etc.), détection de langages et arborescence. |
| **AST Analyzer** | `backend/app/analyzer/ast_analyzer.py`, `code_extractor.py` | Implémenté | Extraction complète via `ast` sans exécution : fonctions, classes, méthodes, types, décorateurs, erreurs de syntaxe, fichiers vides. |
| **Endpoint Detector** | `backend/app/analyzer/endpoint_detector.py` | Implémenté | Détection statique FastAPI et Flask (méthodes HTTP, paramètres de chemin/requête, `request_body`, `response_type`). |
| **Générateurs** | `markdown_generator.py`, `readme_generator.py`, `openapi_generator.py`, `architecture_generator.py` | Implémenté | Génération réelle basée sur l'AST ; OpenAPI 3.0.3 validé (`validate_openapi_spec`) et exporté en JSON/YAML ; diagramme Mermaid. |
| **LLM Agent** | `backend/app/generator/llm_agent.py` | Partiel | Mode déterministe (sans LLM) et mode `ollama` fonctionnels avec validation Pydantic ; fournisseur `openai` non implémenté. |
| **Diff Detector** | `backend/app/detector/diff_detector.py` | Partiel | Détecte `missing` et `obsolete` avec preuves et lignes ; ne produit pas encore `coherent` ni `incorrect`. |
| **RAG** | `backend/app/rag/retriever.py` | Partiel | RAG lexical (indexation par passages avec numéros de lignes et citations) fonctionnel ; **ChromaDB et embeddings vectoriels absents**. |
| **Fine-tuning** | *(non présent dans `backend/`)* | Non implémenté | Modules `dataset_loader.py`, `data_preprocessing.py`, `train.py`, `evaluate.py`, `model_manager.py`, `training_config.py` absents (dépendent aussi du dataset de Zakaria). |
| **Service & API** | `analysis_service.py`, `routes.py`, `schemas.py` | Implémenté | 7 routes obligatoires exposées + Swagger `/docs`. |

---

## C. Tableau des tests

| Module | Tests effectués | Résultat | Problèmes identifiés |
| --- | --- | --- | --- |
| **File Scanner** | `tests/test_file_scanner.py` (3 tests) | Exécutés via `pytest` | Aucun problème bloquant ; manque un test explicite sur les fichiers vides et les très gros fichiers. |
| **AST** | `tests/test_ast_analyzer.py` (3 tests) | Exécutés via `pytest` | Aucun problème bloquant. |
| **Endpoints** | `tests/test_endpoint_detector.py` (2 tests) | Exécutés via `pytest` | Manque un test dédié pour `PUT`, `DELETE`, `PATCH` et les décorateurs non reconnus. |
| **Markdown / README / OpenAPI / Mermaid** | `tests/test_generators.py` (1 test global) | Exécutés via `pytest` | Couverture groupée ; pas de validation OpenAPI par un validateur externe (`openapi-spec-validator`). |
| **LLM** | Appel indirect via `test_generators.py` (mode `none`) | Partiel | Pas de test unitaire dédié simulant un timeout Ollama ou une réponse invalide. |
| **Fine-tuning** | Aucun | Non testable | Modules et dataset réel de Zakaria absents. |
| **RAG** | Testé via `test_api.py` (`POST /ask`) | Partiel | Pas de test unitaire dédié sur les questions sans réponse ; pas de ChromaDB. |
| **Diff Detector** | `tests/test_diff_detector.py` (1 test) | Partiel | Catégories `coherent` et `incorrect` non testées/non implémentées. |
| **FastAPI** | `tests/test_health.py` (2 tests) + `tests/test_api.py` (1 test E2E) | Exécutés via `pytest` | Importation ZIP et clonage GitHub non couverts par des tests automatisés. |
| **Sécurité** | Protection Zip Slip codée dans `routes.py` (`_safe_extract_zip`) | Non testé | Aucun test automatisé vérifiant le rejet d'une archive ZIP malveillante (Zip Slip) ou > 50 Mo. |

---

## D. Bugs et manques détectés

1. **RAG sans ChromaDB :** `retriever.py` utilise une recherche par recouvrement de mots-clés (tokens) au lieu de ChromaDB + embeddings.
2. **Diff Detector incomplet :** `diff_detector.py` ne génère que les catégories `missing` et `obsolete` (pas `coherent` ni `incorrect`, ni calcul de précision/rappel/F1).
3. **LLM Agent :** le fournisseur `openai` est déclaré dans `is_llm_enabled()` mais seul `ollama` et le mode déterministe (`none`) sont implémentés.
4. **Tests manquants :** aucun test automatisé pour l'upload ZIP sécurisé (Zip Slip), les erreurs HTTP `400`/`404`, le RAG sans réponse, ni les timeouts LLM.

---

## E. Fonctionnalités manquantes

- Pipeline de fine-tuning (`dataset_loader.py`, `data_preprocessing.py`, `train.py`, `evaluate.py`, `model_manager.py`, `training_config.py`) — en attente du dataset de Zakaria.
- Base vectorielle **ChromaDB** dans `retriever.py`.
- Catégories `coherent` et `incorrect` dans `diff_detector.py`.

---

## F. Compatibilité avec la Partie 2 (Zakaria)

- **Prêt pour l'intégration frontend :** **Oui.** Les 7 routes obligatoires (`GET /health`, `POST /api/projects/import`, `POST /api/projects/analyze`, `GET /api/projects/{project_id}`, `GET /api/projects/{project_id}/documentation`, `GET /api/projects/{project_id}/discrepancies`, `POST /api/projects/{project_id}/ask`) sont documentées dans `docs/API_CONTRACT.md` et configurées avec CORS pour `http://localhost:8501`.

---

## G. Conclusion

**Statut attribué : `FONCTIONNEL MAIS À AMÉLIORER`**

Le socle backend FastAPI, l'analyseur AST, le détecteur d'endpoints et les 4 générateurs documentaires fonctionnent de bout en bout. Pour atteindre le statut `VALIDÉ POUR INTÉGRATION`, il reste à :
1. Ajouter les tests de sécurité (Zip Slip, taille max, erreurs 400/404) et de RAG sans réponse.
2. Compléter `diff_detector.py` avec les catégories `coherent` et `incorrect`.
3. Décider si vous souhaitez intégrer **ChromaDB** dans `retriever.py` dès maintenant.
