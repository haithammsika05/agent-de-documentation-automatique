# Rapport d'Audit Initial & Plan d'Amélioration — AutoDoc AI

**Date :** 3 décembre 2026

## 1. Classification des fonctionnalités existantes

| Fonctionnalité / Page | État | Observations |
| --- | --- | --- |
| **Backend FastAPI (`backend/`)** | **Fonctionnelle** | 7 routes REST opérationnelles, AST, Endpoints, Générateurs, Diff Detector (4 classes), RAG, tests Pytest. |
| **Client API (`frontend/api_client.py`)** | **Fonctionnelle** | Aligné sur `docs/API_CONTRACT.md`, gestion d'erreurs HTTP/timeout. |
| **Pages Streamlit existantes (1 à 7)** | **À améliorer** | 7 pages présentes (`1_Accueil` à `7_Dataset`), mais il manque : Assistant IA (RAG), Fine-tuning, Évaluation dédiée, Historique persistant, Mes projets, Paramètres, et un design SaaS unifié. |
| **Design SaaS & Identité visuelle** | **À améliorer** | Palette SaaS moderne (bleu foncé, bleu clair, violet IA, cartes, statut backend/IA en bas de sidebar) à unifier. |
| **Dataset (`dataset/`)** | **Fonctionnelle** | D1 à D5 présents avec scripts de nettoyage, validation et split. |
| **Évaluation (`evaluation/`)** | **Fonctionnelle** | Scripts ROUGE, BERTScore, Coverage, Discrepancies et résultats JSON/PNG présents. |
| **Fine-tuning (`training/`)** | **Non implémentée** | Pas de pipeline d'entraînement GPU dans le dépôt (page UI à prévoir avec état explicite sans simulation). |

## 2. Plan d'exécution par phases
1. **Phase 1 (en cours) :** Audit et rapport `docs/IMPROVEMENT_REPORT.md`.
2. **Phase 2 :** Refonte du design SaaS dans `frontend/components/ui.py` et navigation unifiée.
3. **Phase 3 :** Finalisation et ajout des pages manquantes (Assistant IA RAG, Évaluation, Fine-tuning, Historique, Paramètres).
4. **Phase 4 :** Tests, validation et rapport final `docs/FINAL_IMPROVEMENT_REPORT.md`.
