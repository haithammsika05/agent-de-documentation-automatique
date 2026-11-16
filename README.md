# Agent de documentation automatique

Agent de documentation automatique qui analyse un projet Python fourni par URL GitHub publique ou archive ZIP et génère automatiquement un `README.md` ainsi qu'une documentation des API à l'aide de **Python AST** et du modèle **Qwen 2.5 Coder 7B** exécuté localement avec **Ollama**.

---

## 1. Membres du groupe et rôles

| Nom et prénom | Compte GitHub | Rôle principal |
| --- | --- | --- |
| **Mohammed Haitham Msika** | `@haithammsika05` | Coordinateur du projet et consolidateur du pipeline ; livrables 1, 3, 4 ; tâches **T1** (dépôt, environnement, structure), **T3** (analyseur Python AST), **T5** (Ollama + Qwen 2.5 Coder 7B), **T7** (Docker, GitHub Actions, tests d'intégration) |
| **Zakaria Elaimari** | *(voir `docs/equipe.md`)* | Livrable 2 (dataset) ; tâches **T2** (sélection des dépôts Python, licences, échantillon), **T4** (import GitHub et extraction ZIP sécurisée), **T6** (interface Streamlit sombre et connexion FastAPI), **T8** (20 cas de test, mesures et soutenance) |

---

## 2. Sujet et fonctionnalités du MVP

- **Sujet du catalogue :** Agent de documentation automatique
- **F1 — Analyse automatique du code source Python :** extraction avec Python AST des fichiers `.py`, imports, fonctions, classes, paramètres, docstrings et routes API détectables.
- **F2 — Génération automatique du `README.md` :** production d'un README Markdown structuré à partir des informations extraites du projet.
- **F3 — Génération de documentation API :** documentation Markdown des routes/endpoints, paramètres et réponses lorsqu'ils sont détectables dans le code.

---

## 3. Architecture

```mermaid
flowchart TD
    U["Utilisateur"] --> UI["Interface Streamlit"]
    UI -->|"URL GitHub ou fichier ZIP"| API["API FastAPI"]
    API --> ING["Ingestion du projet"]
    ING -->|"Dépôt public"| GH["Git / GitHub"]
    ING -->|"Archive"| ZIP["Extraction ZIP sécurisée"]
    GH --> SRC["Fichiers du projet"]
    ZIP --> SRC
    SRC --> AST["Analyseur Python AST"]
    AST -->|"Imports, classes, fonctions, routes détectées"| DATA["Informations structurées"]
    DATA --> LLM["Ollama - Qwen 2.5 Coder 7B"]
    LLM --> README["Génération README.md"]
    LLM --> APIDOC["Génération documentation API"]
    README --> API
    APIDOC --> API
    API --> UI
    UI --> OUT["Prévisualisation et téléchargement Markdown"]
```

---

## 4. Structure du dépôt

```text
.
├── data/
│   └── sample/                 # Échantillon Python léger (< 10 Mo) et manifeste
├── docs/
│   ├── equipe.md               # Membres et rôles du binôme (S1-2)
│   ├── semaine1/               # Livrables du dossier de lancement (L1 à L4)
│   └── suivi/                  # Fiches de suivi hebdomadaires (S1-6)
├── src/
│   ├── analyzer/               # Analyseur statique Python AST (T3)
│   ├── api/                    # Backend FastAPI (T4)
│   ├── generator/              # Intégration Ollama / Qwen 2.5 Coder 7B (T5)
│   ├── ingestion/              # Import GitHub et extraction ZIP sécurisée (T4)
│   ├── ui/                     # Interface Streamlit (T6)
│   └── main.py                 # Point d'entrée exécutable du squelette (S1-4)
├── tests/
│   └── test_smoke.py           # Tests unitaires et de fumée (pytest)
├── .env.example                # Exemple de configuration sans secret (S1-3)
└── requirements.txt            # Dépendances Python aux versions figées (S1-3)
```

---

## 5. Installation et lancement (environnement reproductible)

### Prérequis
- Python 3.10+
- [Ollama](https://ollama.com/) installé localement avec le modèle `qwen2.5-coder:7b` (`ollama pull qwen2.5-coder:7b`)

### Installation sur un clone neuf
```bash
git clone https://github.com/haithammsika05/agent-de-documentation-automatique.git
cd agent-de-documentation-automatique
python -m venv .venv
# Sous Windows (PowerShell) :
.\.venv\Scripts\Activate.ps1
# Sous Linux / macOS :
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

### Vérification du squelette et exécution des tests
```bash
python -m src.main
pytest -q
```
