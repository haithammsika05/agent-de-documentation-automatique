# Data Card — Dataset AutoDoc AI (Partie 2)

**Responsable :** Zakaria El Aimari  
**Projet :** AutoDoc AI — Agent intelligent de documentation automatique de projets logiciels  
**Date de construction :** 3 décembre 2026  

---

## 1. Vue d'ensemble et nombre d'exemples

Le dataset **AutoDoc AI** est structuré en cinq sous-datasets indépendants au format **JSONL**, totalisant **369 enregistrements** validés :

| Sous-dataset | Fichier | Nombre d'exemples | Train | Validation | Test | Rôle |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **D1 — Code et docstrings** | `dataset/D1_code_docstrings/data.jsonl` | **182** | 120 | 32 | 30 | Génération de docstrings à partir du code source et de la signature |
| **D2 — Projets complets** | `dataset/D2_projects/projects.jsonl` | **15** | 8 | 4 | 3 | Évaluation bout-en-bout (README, architecture, arborescence) |
| **D3 — API et OpenAPI** | `dataset/D3_api_openapi/api.jsonl` | **40** | 22 | 8 | 10 | Génération et validation OpenAPI 3.0.3 (FastAPI / Flask) |
| **D4 — Détection des écarts** | `dataset/D4_anomalies/anomalies.jsonl` | **80** | 56 | 12 | 12 | Classification `coherent`, `obsolete`, `missing`, `incorrect` |
| **D5 — Jeu de test indépendant** | `dataset/D5_test/test.jsonl` | **52** | 0 | 0 | 52 | Évaluation finale stricte (aucun réglage de prompt/modèle autorisé) |
| **Total global** | — | **369** | — | — | — | — |

Répartition globale des splits sur **D1 à D4** (`317` exemples) :
- **Train :** `206` (`65,0 %`)
- **Validation :** `56` (`17,7 %`)
- **Test :** `55` (`17,4 %`)

---

## 2. Sources et attribution des dépôts

Les données proviennent exclusivement de deux types de sources ouvertes :
1. **15 dépôts GitHub open source** clonés en *shallow clone* (`--depth 1`), avec conservation de l'URL GitHub, du commit SHA exact et de la licence SPDX :

| Dépôt GitHub | Commit (préfixe) | Licence SPDX | Langage principal | Framework | Split |
| --- | --- | --- | --- | --- | --- |
| `pallets/click` | `08b803cf32` | `BSD-3-Clause` | Python | Click | `train` |
| `pallets/flask` | `49943b5a94` | `BSD-3-Clause` | Python | Flask | `train` |
| `tiangolo/fastapi` | `1cdd873187` | `MIT` | Python | FastAPI | `train` |
| `encode/starlette` | `3b1f01ec1e` | `BSD-3-Clause` | Python | Starlette | `train` |
| `psf/requests` | `3c7baaa05a` | `Apache-2.0` | Python | Standard | `train` |
| `theskumar/python-dotenv` | `4fbc6ff072` | `BSD-3-Clause` | Python | Standard | `train` |
| `jd/tenacity` | `72a0d432ff` | `Apache-2.0` | Python | Standard | `train` |
| `expressjs/express` | `43fca52d28` | `MIT` | JavaScript | Express | `train` |
| `encode/httpx` | `e347fb5e93` | `BSD-3-Clause` | Python | HTTPX | `validation` |
| `arrow-py/arrow` | `2224255c4a` | `Apache-2.0` | Python | Standard | `validation` |
| `pallets/markupsafe` | `4e111271b1` | `BSD-3-Clause` | Python | Standard | `validation` |
| `fastapi/full-stack-fastapi-template` | `c2a128a529` | `MIT` | Python | FastAPI | `validation` |
| `pallets/itsdangerous` | `672971d66a` | `BSD-3-Clause` | Python | Standard | `test` |
| `encode/uvicorn` | `36a5daab93` | `BSD-3-Clause` | Python | ASGI | `test` |
| `tiangolo/sqlmodel` | `e5a260f87a` | `MIT` | Python | FastAPI/SQLModel | `test` |

2. **CodeXGLUE (`google/code_x_glue_ct_code_to_text`)**, dérivé de CodeSearchNet, collecté via l'API publique Hugging Face *datasets-server* (`36` exemples en `train` : 12 Python, 12 JavaScript, 12 Go), en excluant tout dépôt déjà présent dans les splits `validation` et `test`.

---

## 3. Licences

Toutes les entrées respectent des licences open source permissives et conservent les métadonnées d'attribution (`repo`, `commit`, `license`) :

| Licence | Nombre d'enregistrements (D1..D5) |
| --- | ---: |
| `BSD-3-Clause` | 194 |
| `MIT` | 92 |
| `Apache-2.0` | 47 |
| `CodeSearchNet/OpenSource-Attributed` | 36 |

Les dépôts sans licence permissive vérifiée sont systématiquement rejetés par `clean_data.py` et `validate_data.py`.

---

## 4. Répartition des langages et frameworks

- **Langages sur D1 à D4 (`317` enregistrements) :**
  - `python` : **292** (`92,1 %`)
  - `javascript` : **13** (`4,1 %`)
  - `go` : **12** (`3,8 %`)
- **Frameworks API dans D3 (`40` endpoints) :**
  - `FastAPI` : **28** (`70,0 %`)
  - `Flask` : **12** (`30,0 %`)
- **Labels de détection des écarts dans D4 (`80` exemples) :**
  - `coherent` : **20** (100 % réels, `is_synthetic: false`)
  - `missing` : **20** (`is_synthetic: true`, suppression contrôlée de docstring via AST)
  - `obsolete` : **20** (`is_synthetic: true`, ajout d'un paramètre non documenté sur fonction réelle)
  - `incorrect` : **20** (`is_synthetic: true`, docstring contradictoire sur fonction réelle)
- **Tâches dans D5 (`52` exemples, strictement `test`) :**
  - `docstring_generation` : **30**
  - `discrepancy_detection` : **12**
  - `api_documentation` : **10**

---

## 5. Méthodes de nettoyage et prévention des fuites

Le pipeline reproductible dans `dataset/scripts/` applique les contrôles suivants :
1. **Configuration centralisée (`dataset/repos.yaml`) :** liste versionnée des 15 dépôts open source avec licence permissive vérifiée (`MIT`, `BSD-3-Clause`, `Apache-2.0`) et split assigné par dépôt.
2. **Analyse statique sans exécution (`collect_data.py`) :** extraction via `ast.parse` et `tree-sitter` (aucun import ni exécution de code tiers).
3. **Nettoyage et normalisation (`clean_data.py`) :**
   - Normalisation des fins de ligne (`\n`), suppression des caractères nuls (`\x00`) et espaces de fin de ligne.
   - Filtrage strict de la liste blanche de licences, détection et rejet du **code minifié** (`is_minified_code`), anonymisation des **données personnelles (PII)** (`[EMAIL_REDACTED]`, `[IP_REDACTED]`, `[PHONE_REDACTED]`).
   - Détection et neutralisation (`[REDACTED]`) des secrets/clés API (`sk-`, `ghp_`, `AKIA`, `Bearer`, clés privées, variables sensibles).
   - Déduplication par signature sémantique SHA-256 et identifiant unique.
4. **Génération SFT & filtre qualité (`generate_instruction_pairs.py`) :** création des paires `(instruction, input, output)` à partir des faits AST (avec support optionnel d'un modèle Ollama « professeur »), validation OpenAPI 3 stricte (`openapi-spec-validator`) et vérification que les symboles cités existent dans le code avant export dans `dataset/sft/{train,validation,test}.jsonl`.
5. **Découpage par projet (`split_dataset.py`) :** séparation stricte par dépôt (`repo`) pour garantir **zéro chevauchement** entre `train`, `validation` et `test` (vérifié automatiquement dans `validate_data.py`).
6. **Isolation du jeu de test D5 :** `D5` provient exclusivement des dépôts réservés au split `test` (`pallets/itsdangerous`, `encode/uvicorn`, `tiangolo/sqlmodel`).

---

## 6. Limites

- **Dominance de Python :** l'analyseur AST du backend (Partie 1) ciblant Python, FastAPI et Flask, le dataset est majoritairement Python (`92,1 %`), avec une couverture limitée pour JavaScript et Go.
- **Taille modérée :** `369` enregistrements au total, adaptée à l'évaluation universitaire et au prototypage rapide, mais insuffisante pour un pré-entraînement complet de LLM.
- **Données synthétiques contrôlées dans D4 :** les `60` cas d'anomalies (`missing`, `obsolete`, `incorrect`) ont été générés par perturbation contrôlée de fonctions open source réelles (marqués explicitement `is_synthetic: true`) faute de corpus public annoté standard pour ces 4 classes exactes.
- **OpenAPI de référence dans D3 :** les spécifications `reference_openapi` sont dérivées statiquement de la signature AST, des décorateurs et de la docstring des endpoints collectés.

---

## 7. Biais éventuels

- **Biais de qualité vers des dépôts populaires :** les dépôts retenus (Pallets, Encode, FastAPI, Requests) sont très bien maintenus et possèdent des docstrings plus propres et normalisées que la moyenne des projets industriels ou étudiants.
- **Biais de formulation dans D4 (`incorrect` / `obsolete`) :** les perturbations automatisées introduisent des motifs réguliers (par exemple l'ajout d'un paramètre `strict_mode` pour `obsolete` ou une formulation type pour `incorrect`). Un modèle évalué uniquement sur D4 pourrait surestimer sa capacité à détecter des écarts subtils dans la nature.
- **Biais de domaine web :** D3 et une partie de D2 privilégient les frameworks web REST Python (`FastAPI`, `Flask`), ce qui reflète le périmètre d'AutoDoc AI mais sous-représente les applications CLI, GUI ou de calcul scientifique.
