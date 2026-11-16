# Livrable 3 : maquette globale

**Rédacteur :** Mohammed Haitham Msika  
**Relecteur :** Zakaria Elaimari  
**Fichiers :** `docs/semaine1/3-maquette.md` + `docs/semaine1/img/`

## 3.1 Schéma d'architecture

Le système utilise une interface Streamlit, une API FastAPI, un module d'ingestion GitHub/ZIP, un analyseur Python AST et Ollama exécutant Qwen 2.5 Coder 7B.

```mermaid
flowchart TD
    U[Utilisateur] --> UI[Interface Streamlit]
    UI -->|URL GitHub ou fichier ZIP| API[API FastAPI]
    API --> ING[Ingestion du projet]
    ING -->|Dépôt public| GH[Git / GitHub]
    ING -->|Archive| ZIP[Extraction ZIP sécurisée]
    GH --> SRC[Fichiers du projet]
    ZIP --> SRC
    SRC --> AST[Analyseur Python AST]
    AST -->|Imports, classes, fonctions, routes détectées| DATA[Informations structurées]
    DATA --> LLM[Ollama - Qwen 2.5 Coder 7B]
    LLM --> README[Génération README.md]
    LLM --> APIDOC[Génération documentation API]
    README --> API
    APIDOC --> API
    API --> UI
    UI --> OUT[Prévisualisation et téléchargement Markdown]
```

## 3.2 Légende du schéma

| Composant | Rôle | Fonctionnalité |
|---|---|---|
| Streamlit | Interface d'importation, de consultation et de téléchargement. | F1, F2, F3 |
| FastAPI | Reçoit les demandes et orchestre les services backend. | F1, F2, F3 |
| Git/GitHub et extraction ZIP | Récupèrent le projet fourni par l'utilisateur. | F1 |
| Python AST | Analyse les fichiers Python et extrait les éléments structurels. | F1 |
| Ollama / Qwen 2.5 Coder 7B | Produit les contenus documentaires à partir des données extraites. | F2, F3 |
| Générateur Markdown | Prépare le README et la documentation API téléchargeables. | F2, F3 |

## 3.3 Maquette des écrans

L'application comportera une seule interface Streamlit avec plusieurs sections, dans un design moderne et professionnel en thème sombre.

| Écran / section | Image | Fonctionnalités affichées | Action principale de l'utilisateur |
|---|---|---|---|
| Section 1 — Importation | À créer dans `docs/semaine1/img/` | Champ URL GitHub, import ZIP, informations sur le projet. | Fournir le projet à analyser. |
| Section 2 — Analyse | À créer dans `docs/semaine1/img/` | Résumé du projet, fichiers Python, classes, fonctions, imports et éléments API détectés. | Lancer et consulter l'analyse. |
| Section 3 — Documentation | À créer dans `docs/semaine1/img/` | Prévisualisation du README et de la documentation API, boutons de téléchargement. | Consulter et télécharger les fichiers Markdown. |

**Note :** les captures ou maquettes graphiques restent à produire et à déposer dans `docs/semaine1/img/`. Le présent tableau décrit les vues attendues ; il ne prétend pas que les images sont déjà jointes.

## 3.4 Parcours utilisateur

Interface unique : l'utilisateur choisit d'abord le mode d'entrée (URL GitHub ou ZIP), fournit le projet et lance l'analyse. La section d'analyse affiche les éléments extraits par Python AST. Après génération par Qwen via Ollama, les sections de résultat affichent le README et la documentation API. L'utilisateur peut enfin télécharger chaque document au format Markdown.

**Critères d'acceptation**
- [x] Chaque composant technique principal apparaît dans le schéma.
- [x] Le parcours d'une requête est représenté de bout en bout.
- [x] Les trois fonctionnalités du MVP sont visibles dans les sections de l'interface.
- [x] Le schéma est écrit en Mermaid.
- [ ] Les maquettes/captures d'écran sont déposées dans `docs/semaine1/img/`.
