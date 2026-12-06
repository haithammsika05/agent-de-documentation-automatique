# Audit avant rédaction du rapport LaTeX (projet 14)

Date : 6 décembre 2026. Ce fichier liste ce que contient le dépôt, ce que je peux mesurer, ce qui fonctionne, et ce que seuls les deux étudiants peuvent remplir. **Rien ne sera rédigé avant que vous ayez validé les 3 décisions de la section 6.**

## 1. Deux versions coexistent dans le dépôt

| | AutoDoc AI (version committée) | DocuAgent AI 1.0.0 (copie de travail) |
|---|---|---|
| Emplacement | branche `main`, commit `19701ec` (5 déc.), tag `legacy-before-rebuild` | dossier ouvert dans cet espace, **non committée** (148 fichiers supprimés, 13 nouveaux dossiers/fichiers) |
| Interface | **Streamlit**, 12 pages (`frontend/pages/1_Accueil.py` … `12_Parametres.py`), dont **Assistant IA (RAG)** | **React** (Vite/TypeScript), 13 pages, pas de page chat/RAG |
| Backend | FastAPI 0.115.5, AST, tree-sitter JS/TS, RAG, diff, mode incrémental, CLI | FastAPI 0.165, AST + tree-sitter JS/TS/Java, 62 routes, Watchdog, SQLite |
| Tests | 14 fichiers dans `backend/tests/`, **non exécutés** (exécution interrompue à votre demande) | 8 fichiers, **74 tests, tous passent** (mesuré aujourd'hui) |
| CI | `.github/workflows/backend-ci.yml`, `autodoc-incremental.yml` | aucune (supprimée lors de la reconstruction) |
| Conforme à « interface Streamlit » | oui | **non** |
| Auteurs | Haitham + Zakaria (README : Zakaria = dataset, frontend Streamlit, évaluation) | reconstruite dans cette session avec Claude Code (à déclarer en annexe D) |

La consigne demande des captures réelles, une interface Streamlit, une page assistant/chat et de lire la version dans le dépôt. Seule AutoDoc AI remplit tout cela ; seule DocuAgent 1.0.0 a été mesurée jusqu'ici.

## 2. Ce que je peux mesurer (DocuAgent 1.0.0)

| Mesure | État | Source / sortie |
|---|---|---|
| Tests | 74/74 passent | `python -m pytest` |
| Couverture | **pas encore mesurable** : `pytest-cov` absent | — |
| Dataset | 1 214 exemples vérifiés / 1 500 visés ; train 963, validation 130, test 121 ; 984 synthétiques, 230 GitHub (15 dépôts, MIT/BSD/Apache) | `dataset/reports/statistics.json`, `dataset/splits/split_report.json` |
| Évaluation statique | toutes les métriques de faits = 1,0, ROUGE-L 0,88 sur 7 cas de test (attendu : même analyseur que le validateur) | `dataset/evaluation/latest.json` |
| Modèle de base `qwen2.5-coder:7b` | 1er essai : **6 cas sur 7 en dépassement de délai à 120 s** (inexploitable). 2e essai avec délai de 600 s **en cours** (11 étapes sur 21) | journal `eval2.log` |
| Modèle affiné | **impossible** : pas de GPU CUDA, peft/trl/datasets absents ; rien n'a été entraîné | `training/scripts/check_resources.py` |
| Temps de réponse | 77 s pour une fonction sur CPU (un seul essai) | `POST /api/llm/test` |
| Validité OpenAPI, F1 des écarts | mesurés par le script d'évaluation (mode statique) | `backend/app/services/evaluation_service.py` |

## 3. Pages de l'interface

- **DocuAgent 1.0.0 (React)** : le tableau de bord se charge aujourd'hui (4 projets importés) ; les pages Dataset et Projets et l'import ont été utilisés dans cette session. Les 13 pages seront vérifiées pendant les captures ; toute page cassée ira dans la section Limites.
- **AutoDoc AI (Streamlit)** : 12 pages existent dans le code ; **aucune n'a été lancée dans cette session**. Sa version épinglée de FastAPI (0.115.5) est incompatible avec le Starlette installé : il lui faut son propre environnement virtuel.

## 4. Outils absents de cette machine

| Outil | Pour | Taille / remarque |
|---|---|---|
| LaTeX (Tectonic conseillé, ou MiKTeX) | compiler `rapport.pdf` et vérifier ≤ 20 pages | Tectonic : un exécutable d'environ 30 Mo + paquets téléchargés à la première compilation. MiKTeX : environ 1 Go |
| Playwright + Chromium | `scripts/capture_screens.py` | `pip install playwright` + `playwright install chromium` (environ 150 Mo) |
| pytest-cov | couverture | petit paquet pip |
| Logo EMSI | page de garde | `figures/logo_emsi.png` absent : je laisserai un emplacement |

## 5. [à compléter] que seuls les étudiants peuvent remplir

- Intitulé exact de la filière et nom de l'enseignant (à vérifier).
- Compte GitHub de Zakaria (l'historique Git montre `elaimarizakaria36-png`, à confirmer).
- Rôle principal de chaque membre, et « Rédaction : [prénom] » pour chaque section.
- Date de remise.
- Répartition réelle des tâches T1 à T8 (Git compte 26 commits pour Haitham et 4 pour Zakaria ; un commit ne mesure pas le travail).
- Cause de l'absence d'activité du 17 au 29 novembre.
- Annexe D : outils d'IA utilisés par chaque membre pour AutoDoc AI.
- Accord de l'enseignant sur le passage de Streamlit à React (seulement si vous choisissez B ou C ci-dessous).

## 6. Décisions à prendre

1. **Version à décrire**
   - A : AutoDoc AI (Streamlit, committée).
   - B : DocuAgent 1.0.0 (React, non committée).
   - C : les deux (1.0.0 comme version rendue, AutoDoc AI décrite comme l'itération précédente, captures de la 1.0.0 seulement).

   Ma recommandation est **B ou C**, car c'est la seule version que j'ai mesurée. Avec B ou C, il faut d'abord committer la 1.0.0 pour que le rapport décrive une version présente dans le dépôt.
2. **Installations** : puis-je installer Tectonic, Playwright + Chromium et pytest-cov (dans `.venv`) ?
3. **Évaluation du modèle de base** : attendre la fin de l'essai à 600 s (encore plusieurs dizaines de minutes sur CPU), ou la présenter comme partielle ?
