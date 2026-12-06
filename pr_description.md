## Résumé
Reconstruction complète du projet en **DocuAgent AI 1.0.0**, qui remplace l'arborescence AutoDoc AI (conservée sous le tag `legacy-before-rebuild`), et ajout du compte rendu LaTeX.

- **Backend FastAPI** (62 routes) : import ZIP sécurisé (aucun code importé n'est exécuté), analyse Python AST et Tree-sitter (JS/TS/Java), détection d'endpoints (FastAPI, Flask, Django, Express, Spring), génération README / OpenAPI 3.0.3 / Mermaid, détection des écarts code-documentation, LLM local Ollama avec rejet des paramètres et exceptions inventés.
- **Frontend React / Vite / TypeScript** : 13 pages. Correction du proxy Vite (`^/api/`) pour que `/api-explorer` ne renvoie plus 404.
- **Dataset DocuAgent-CodeDoc** : 1 214 exemples vérifiés (objectif 1 500 **non atteint**), 81 % synthétiques, partition sans fuite.
- **Affinage LoRA/QLoRA** : scripts livrés, **aucun entraînement exécuté** (pas de GPU) ; le mode `finetuned` est marqué `not_run`.
- **Évaluation** : statique contre Qwen2.5-Coder 7B de base sur 7 cas ; statique seul sur 121 cas.
- **Rapport** : `rapport_latex/` (sources, figures, sorties brutes) et `rapport docuagent.pdf` de 20 pages.

## Tests
- `python -m pytest` : 74 réussis (sortie dans `rapport_latex/evaluation/resultats/pytest_sortie.txt`).
- Pas d'intégration continue dans cette version ; images Docker non construites.

## À faire avant fusion
- Compléter les champs `[à compléter]` / `[à vérifier]` du rapport (liste dans `rapport_latex/README.txt`) et relire le PDF.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
