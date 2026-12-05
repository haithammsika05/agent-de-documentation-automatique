# Rapport d'Évaluation Comparatif — AutoDoc AI

**Date d'exécution :** 2026-12-05 17:57:58 UTC  
**Jeu de test utilisé :** `dataset/D5_test/test.jsonl` (et projets D2 `test` + `sample_python_project`)  
**Politique d'intégrité :** Tous les scores proviennent d'exécutions réelles (aucun score fictif). Les configurations LLM (modèle de base vs modèle affiné) apparaissent comme indisponibles si le serveur Ollama ou le modèle GGUF n'est pas encore déployé.

---

## Synthèse comparative (Base vs Affiné vs AST déterministe)

| Axe d'évaluation | Configuration | Disponible | Score principal |
| --- | --- | --- | --- |
| Validité OpenAPI 3 | `deterministic_ast` | Oui | 100.00 % |
| Validité OpenAPI 3 | `base_model (qwen2.5-coder:7b)` | Non | — |
| Validité OpenAPI 3 | `finetuned_model (autodoc-coder)` | Non | — |
| ROUGE-L | `deterministic_ast` | Oui | F1 0.0959 |
| ROUGE-L | `base_model (qwen2.5-coder:7b)` | Non | — |
| ROUGE-L | `finetuned_model (autodoc-coder)` | Non | — |
| BERTScore | `deterministic_ast` | Oui | F1 0.8071 |
| BERTScore | `ollama_qwen2.5_3b` | Oui | F1 0.8095 |
| Fidélité au code | `deterministic_ast` | Oui | 100.00 % (score 1.0000) |
| Fidélité au code | `base_model (qwen2.5-coder:7b)` | Non | — |
| Fidélité au code | `finetuned_model (autodoc-coder)` | Non | — |
| F1 Détection d'écarts | `diff_detector (AST)` | Oui | Macro F1 1.0000 |

---

## 1. Validité OpenAPI 3 (`D5_test` — `api_documentation`)

- **Exemples évalués :** `10`

| Configuration | Disponible | Valides | Taux de validité (%) | Détail / Raison |
| --- | --- | ---: | ---: | --- |
| `deterministic_ast` | Oui | 10/10 | 100.00 % | — |
| `base_model (qwen2.5-coder:7b)` | Non | — | — | Ollama indisponible ou modèle `qwen2.5-coder:7b` absent sur http://localhost:11434 |
| `finetuned_model (autodoc-coder)` | Non | — | — | Modèle affiné `autodoc-coder` non installé dans Ollama (`ollama create autodoc-coder -f training/Modelfile`) |

Graphique : `evaluation/results/openapi_comparison.png`

---

## 2. Fidélité au code source (anti-hallucination)

| Configuration | Disponible | Sans hallucination (%) | Score grounding moyen |
| --- | --- | ---: | ---: |
| `deterministic_ast` | Oui | 100.00 % | 1.0000 |
| `base_model (qwen2.5-coder:7b)` | Non | — | — |
| `finetuned_model (autodoc-coder)` | Non | — | — |

Graphique : `evaluation/results/faithfulness_comparison.png`

---

## 3. Évaluation ROUGE-L (`D5_test` — génération de descriptions)

- **Nombre d'exemples évalués :** `30`

| Configuration | Disponible | Precision | Recall | ROUGE-L F1 |
| --- | --- | ---: | ---: | ---: |
| `deterministic_ast` | Oui | 0.1040 | 0.1042 | 0.0959 |
| `base_model (qwen2.5-coder:7b)` | Non (Serveur Ollama inaccessible ou modèle `qwen2.5-coder:7b` absent sur http://localhost:11434) | — | — | — |
| `finetuned_model (autodoc-coder)` | Non (Serveur Ollama inaccessible ou modèle `autodoc-coder` absent sur http://localhost:11434) | — | — | — |

Graphique : `evaluation/results/rouge_comparison.png`

---

## 4. Évaluation BERTScore (similarité sémantique)

- **Modèle :** `distilbert-base-multilingual-cased`

| Configuration | Disponible | Precision | Recall | BERTScore F1 |
| --- | --- | ---: | ---: | ---: |
| `deterministic_ast` | Oui | 0.7934 | 0.8219 | 0.8071 |
| `ollama_qwen2.5_3b` | Oui | 0.7942 | 0.8259 | 0.8095 |

Graphique : `evaluation/results/bertscore_comparison.png`

---

## 5. Détection des écarts (`Precision`, `Recall`, `F1-score`)

- **Dataset :** `D5_test (discrepancy_detection)` (`12` exemples)
- **Accuracy globale :** `1.0000`
- **Macro avg F1 :** `1.0000` (Precision `1.0000`, Recall `1.0000`)
- **Weighted avg F1 :** `1.0000`

| Classe | Precision | Recall | F1-score | Support |
| --- | ---: | ---: | ---: | ---: |
| `coherent` | 1.0000 | 1.0000 | 1.0000 | 3 |
| `missing` | 1.0000 | 1.0000 | 1.0000 | 3 |
| `obsolete` | 1.0000 | 1.0000 | 1.0000 | 3 |
| `incorrect` | 1.0000 | 1.0000 | 1.0000 | 3 |

> **Observation technique :** Le détecteur d'écarts gère désormais les 4 classes (`coherent`, `missing`, `obsolete` sur signatures/paramètres et `incorrect` sur contradictions sémantiques).

Graphique : `evaluation/results/discrepancy_metrics.png`

---

## 6. Couverture documentaire

- **Projets évalués :** `4`
- **Couverture moyenne avant AutoDoc AI (docstrings existantes) :** `59.85 %`
- **Couverture moyenne après AutoDoc AI (`modules.md` + `openapi`) :** `100.00 %`

| Projet | Fichiers Python | Éléments documentables | Avant (%) | Après AutoDoc AI (%) |
| --- | ---: | ---: | ---: | ---: |
| `sample_python_project` | 3 | 7 | 100.00 % | 100.00 % |
| `itsdangerous` | 5 | 11 | 72.73 % | 100.00 % |
| `uvicorn` | 5 | 3 | 66.67 % | 100.00 % |
| `sqlmodel` | 5 | 5 | 0.00 % | 100.00 % |

Graphique : `evaluation/results/coverage_comparison.png`
