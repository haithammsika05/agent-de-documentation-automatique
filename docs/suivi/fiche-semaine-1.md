# Fiche de suivi, semaine 1 : cadrage et lancement du projet

Nov 16, 2026 · @Larhlimi

## Mode d'emploi

Cette fiche fixe votre projet et prouve que le groupe a démarré : elle compte pour 5 points sur 100. Les fiches des semaines 2 et 3 comptent chacune pour 10 points.

- Une seule fiche par groupe, remplie ensemble et relue par chaque membre.
- Dépôt de la fiche : `docs/suivi/fiche-semaine-1.md` dans le dépôt GitHub du groupe (push S1-6 de la liste des push).
- Date limite : fin de la semaine 1 du projet, à la date annoncée en séance.
- Réponses courtes et vérifiables : un chiffre, un lien ou un nom de fichier valent mieux qu'une phrase générale.
- Si un point n'est pas encore tranché, écrivez « à décider » et la date de décision, plutôt que de laisser la case vide.

Rappel du barème du projet, sur 100 : application finale 20, dépôt GitHub 20, fiches hebdomadaires 25 (5 + 10 + 10), soutenance 20, compte rendu 15.

## 1. Identification du groupe

| Élément | Votre réponse |
| --- | --- |
| Nom du groupe | Binôme Msika – Elaimari |
| Titre du projet | Agent de documentation automatique |
| Sujet : numéro du catalogue, ou « hors catalogue » | Sujet du catalogue « Agent de documentation automatique » (numéro exact : à compléter par Mohammed avant remise) |
| Adresse du dépôt GitHub | https://github.com/haithammsika05/agent-de-documentation-automatique.git (à confirmer par Mohammed) |
| Enseignant ajouté au dépôt (oui ou non) | À compléter par Mohammed avant le push S1-6 |
| Date de remise de la fiche | 16 novembre 2026 |

Membres du groupe (2 à 4 lignes) :

| Nom et prénom | Compte GitHub | Rôle principal dans le projet |
| --- | --- | --- |
| Mohammed Haitham Msika | à compléter par Mohammed | Coordinateur du projet et consolidateur du pipeline ; livrables 1 (descriptif), 3 (maquette) et 4 (pipeline) ; tâches T1 (dépôt, environnement, structure), T3 (analyseur AST), T5 (Ollama + Qwen 2.5 Coder 7B), T7 (Docker, GitHub Actions, tests d'intégration) |
| Zakaria Elaimari | à remplir par Zakaria lui-même | Livrable 2 (dataset) ; tâches T2 (sélection des dépôts Python, licences, échantillon), T4 (import GitHub et extraction ZIP sécurisée), T6 (interface Streamlit sombre et connexion FastAPI), T8 (20 cas de test, mesures et soutenance) |

## 2. Sujet et besoin

| Question | Votre réponse |
| --- | --- |
| Besoin en une phrase | Générer automatiquement un `README.md` et une documentation d'API fidèles au code réel d'un projet Python afin d'éviter une rédaction manuelle longue, incomplète ou obsolète. |
| Utilisateur final : qui se sert de l'application | Étudiants, développeurs Python et petites équipes souhaitant documenter rapidement leurs projets Python. |
| Ce que fait l'application, vu par l'utilisateur (3 lignes au plus) | 1. L'utilisateur ouvre l'interface Streamlit et fournit l'URL d'un dépôt GitHub public ou importe une archive ZIP d'un projet Python.<br>2. Le backend FastAPI extrait les fichiers, analyse la structure du code avec Python AST (imports, classes, fonctions, arguments, docstrings, routes API) et interroge Qwen 2.5 Coder 7B via Ollama.<br>3. L'utilisateur consulte l'analyse, prévisualise le `README.md` et la documentation API générés, puis les télécharge au format Markdown (`.md`). |
| Approche retenue (règles, apprentissage, RAG, agent) et raison du choix | **Analyse statique par règles (`Python AST`) + génération par LLM local (`Qwen 2.5 Coder 7B` via `Ollama`)**, sans RAG ni base vectorielle : Python AST fournit une représentation exacte du code qui évite au modèle d'inventer des fonctions ou routes absentes, et Ollama permet une exécution locale sans dépendre d'une API payante. |
| Conséquence d'une erreur de l'application, et validation humaine prévue | **Conséquence :** omission ou description imprécise d'une fonction/route dans le Markdown généré (le code source du projet n'est jamais modifié). **Validation humaine :** prévisualisation des documents dans Streamlit et relecture par le développeur avant téléchargement et publication. |
| Sujet hors catalogue : projet du catalogue auquel il est comparable | Sujet issu du catalogue, cadré sur 3 fonctionnalités (analyse AST Python, génération `README.md`, génération doc API) sans RAG ni multi-langage (voir `docs/semaine1/1-descriptif.md`, section 1.7). |

## 3. Périmètre

La version minimale est le parcours complet le plus simple, de la demande de l'utilisateur jusqu'à la réponse affichée. Elle doit fonctionner à la fin de la semaine 2.

| Rubrique | Votre réponse |
| --- | --- |
| Version minimale : le parcours que vous montrerez en semaine 2 | Fournir un projet Python (URL GitHub publique ou archive ZIP) → récupération/extraction sécurisée côté backend (T4) → extraction par Python AST des imports, classes, fonctions, arguments, docstrings et routes (T3) → génération par Qwen 2.5 Coder 7B via Ollama du `README.md` et de la documentation API au format Markdown sans inventer d'éléments absents (T5). |
| Fonction 1, indispensable | **F1 — Analyse automatique du code source Python :** extraction avec Python AST des fichiers `.py`, imports, fonctions, classes, paramètres, docstrings et routes API détectables après import par URL GitHub publique ou fichier ZIP. |
| Fonction 2, indispensable | **F2 — Génération automatique du `README.md` :** production d'un README Markdown structuré (présentation, installation, utilisation, dépendances, structure du projet) à partir des informations réellement extraites du projet. |
| Fonction 3, si le temps le permet | **F3 — Génération de documentation API (incluse dans le MVP) :** production d'une documentation Markdown des routes/endpoints, de leurs paramètres et réponses lorsqu'ils sont identifiables dans le code source. |
| Hors périmètre : ce que vous ne ferez pas | Langages autres que Python (Java, JS, PHP…), génération/modification du code source, correction de bugs ou refactorisation, dépôts privés nécessitant une authentification, analyse de binaires/images/PDF, entraînement ou fine-tuning de modèle, mise à jour automatique à chaque commit, base de données / base vectorielle / RAG, déploiement public multi-utilisateur. |

## 4. Architecture et technologies

| Composant | Choix prévu | Dossier ou fichier dans le dépôt |
| --- | --- | --- |
| Cœur : modèle, agent ou chaîne RAG | Analyse statique `Python AST` + modèle `Qwen 2.5 Coder 7B` exécuté localement avec `Ollama` (aucun RAG) | `src/analyzer/` et `src/generator/` |
| API | `FastAPI` (orchestration de l'importation, de l'analyse AST et de la génération Markdown) | `src/api/` |
| Interface | `Streamlit` en thème sombre (3 sections : Importation, Analyse, Documentation avec téléchargement `.md`) | `src/ui/` |
| Données et stockage | Fichiers locaux (clonage Git / extraction ZIP sécurisée), échantillon léger (< 10 Mo) et manifeste ; aucune base de données ni base vectorielle | `data/sample/`, `data/sample/repositories.md` |
| Tests | `pytest` (tests unitaires et d'intégration) + `Docker` / `Docker Compose` + `GitHub Actions` | `tests/`, `.github/workflows/`, `Dockerfile`, `docker-compose.yml` |
| Services externes et clés nécessaires | `Ollama` en local (`qwen2.5-coder:7b`, sans clé API payante), `Git` / `GitHub` (dépôts publics, sans token requis) ; configuration dans `.env.example` | `.env.example`, `requirements.txt` |

Joignez un schéma d'architecture au dépôt (`docs/architecture.png`, ou un diagramme Mermaid dans le README) et indiquez son lien ici :
- Schéma Mermaid rédigé dans `docs/semaine1/3-maquette.md` (section 3.1) et repris dans `README.md` :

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

## 5. Données

Règle du cours : uniquement des données publiques, fictives ou anonymisées.

| Question | Votre réponse |
| --- | --- |
| Origine des données (source, licence) | Dépôts Python publics sur GitHub sélectionnés uniquement sous licences **MIT, Apache 2.0 ou BSD** (vérifiées individuellement), complétés au besoin par des projets Python fictifs de repli créés par l'équipe (`docs/semaine1/2-dataset.md`). |
| Volume disponible aujourd'hui | Cible : **10 repositories Python** + **1 échantillon léger (< 10 Mo)** dans `data/sample/`. Les volumes exacts (nombre de fichiers, lignes de code, Mo) ne sont pas encore mesurés : **à mesurer lors de la tâche T2 / push S1-5 (décision d'ici le 18/11/2026)**. |
| Format | Fichiers `.py`, `README.md` éventuels, fichiers de dépendances (`requirements.txt`, `pyproject.toml`) et fichiers de licence. |
| Données personnelles : non, ou oui avec la méthode d'anonymisation | **Non** : code source public ou fictif uniquement. Inspection prévue lors de T2 pour exclure ou masquer tout secret, token, clé ou donnée personnelle éventuelle. |
| Jeu d'essai versionné dans le dépôt : chemin du fichier ou du script | `data/sample/` (échantillon Python léger < 10 Mo) et `data/sample/repositories.md` (manifeste des 10 dépôts et licences, tâche T2 / push S1-5). |

### Description du jeu de données

Décrivez le jeu de données tel qu'il est aujourd'hui, chiffres à l'appui. Chaque chiffre doit pouvoir être recalculé par un script du dépôt. Si votre projet n'utilise pas de tableau de données (agent, questions sur des documents), décrivez de la même façon votre corpus de documents ou votre jeu de cas d'évaluation.

Vue d'ensemble :

| Caractéristique | Votre réponse |
| --- | --- |
| Ce que représente une ligne (ou un document) | Un projet Python du corpus (ou un cas de test du jeu d'évaluation composé d'un projet Python et de son relevé de référence). |
| Nombre de lignes ou de documents | **10** repositories Python visés dans le corpus (dont **1** échantillon léger versionné dans `data/sample/` en S1) et **20** cas de test minimum pour l'évaluation. |
| Nombre de variables (colonnes) | **6** champs descriptifs par entrée du manifeste/jeu de test : identifiant/URL, licence, nombre de fichiers `.py`, lignes de code, présence d'API, éléments de référence attendus. |
| Période couverte et langue | Code source en Python ; commentaires et README en français ou anglais selon chaque dépôt ; aucune période temporelle imposée. |
| Variable cible ou réponse attendue, s'il y en a une | Relevé manuel de référence (imports, fonctions, classes, arguments, docstrings, routes API présents dans le code) et documents Markdown attendus (`README.md` + documentation API sans éléments inventés). |
| Répartition de la cible : effectif par classe, ou minimum, moyenne et maximum | Répartition exacte sur les 10 dépôts et 20 cas (projets simples, multi-fichiers, avec routes API, sans API, cas d'erreur ZIP/syntaxe) : **à mesurer après sélection finale des 10 dépôts (T2 / S2-2, d'ici le 20/11/2026)**. |
| Pour un corpus de textes : longueur moyenne d'un document, en mots | Non encore mesurée (sélection définitive et téléchargement des 10 dépôts en cours dans T2) : **à mesurer par script d'ici le 18/11/2026**. |
| Valeurs manquantes et doublons : nombre et traitement prévu | Non encore mesurés sur les 10 dépôts ; lors de l'inspection (T2), exclusion des fichiers doublons ou hors périmètre, conservation de cas avec docstrings absentes pour tester la robustesse, rejet des erreurs de syntaxe Python et des archives ZIP invalides. |
| Découpage prévu : entraînement, test, évaluation | **Aucun entraînement ni fine-tuning** (modèle Qwen 2.5 Coder 7B utilisé tel quel via Ollama) : 100 % du corpus (10 dépôts + projets fictifs de repli, soit ≥ 20 cas) sert au développement et à l'évaluation. |
| Script qui recalcule ces chiffres : chemin dans le dépôt | À créer dans `scripts/describe_dataset.py` et `tests/evaluation.py` (push S1-5 / S2-2, d'ici le 20/11/2026). |

Dictionnaire des variables (une ligne par colonne utilisée dans le manifeste / jeu de cas d'évaluation) :

| Variable | Type (texte, nombre, catégorie, date) | Signification | Exemple de valeur | Valeurs manquantes (%) |
| --- | --- | --- | --- | --- |
| `repo_url_or_id` | Texte | URL GitHub du dépôt public ou identifiant du projet d'essai local | `data/sample/demo_project` | 0 % (attendu) |
| `license` | Catégorie | Licence ouverte vérifiée du projet | `MIT`, `Apache-2.0`, `BSD` | 0 % (bloquant) |
| `py_files_count` | Nombre | Nombre de fichiers `.py` du projet | À calculer sur l'échantillon (T2) | 0 % (attendu) |
| `loc_count` | Nombre | Nombre total de lignes de code Python | À calculer sur l'échantillon (T2) | 0 % (attendu) |
| `case_category` | Catégorie | Type de cas de test (simple, multi-fichiers, avec API, sans API, erreur) | `avec_api` | 0 % (attendu) |
| `expected_elements` | Texte | Relevé manuel des fonctions, classes, imports et routes API attendus | `{"functions": [...], "routes": [...]}` | 0 % (attendu) |

Trois exemples tirés du jeu de données (typologie définie au livrable 2, section 2.5) :

| Exemple (entrée) | Réponse ou étiquette attendue | Nature de l'exemple : cas simple, cas difficile, cas limite |
| --- | --- | --- |
| Petit projet Python mono-fichier avec fonctions typées, paramètres et docstrings | Extraction complète des imports, fonctions, arguments et docstrings par AST ; `README.md` généré décrivant fidèlement le module | **Cas simple** |
| Projet Python multi-fichiers contenant des classes, dépendances (`requirements.txt`) et routes FastAPI sans toutes les docstrings | Extraction de la structure multi-fichiers et des endpoints API ; génération du `README.md` et de la documentation API sans inventer de routes absentes | **Cas difficile** |
| Archive ZIP invalide (ou chemin dangereux), dépôt GitHub inaccessible, ou projet Python sans aucune route API | Rejet sécurisé avec message d'erreur explicite (pour ZIP invalide / URL inaccessible) ou génération du README en indiquant qu'aucun endpoint API n'est présent | **Cas limite** |

Limites connues du jeu de données (taille, déséquilibre entre classes, biais, données générées) :
- La sélection finale des 10 dépôts GitHub et la mesure de leurs volumes réels ne sont pas encore achevées à la date de rédaction du dossier (tâche T2 à finaliser par Zakaria Elaimari).
- Corpus restreint (10 dépôts publics et au moins 20 cas de test) limité exclusivement au langage Python.
- La détection des routes API dépend des conventions/décorateurs effectivement présents dans le code analysé par Python AST.
- Les projets Python fictifs prévus en solution de repli (`data/sample/`) garantissent la disponibilité des données mais sont moins complexes que de grands dépôts réels.

## 6. Critères de réussite

Un critère est mesurable s'il a une valeur cible et une façon de la vérifier. Donnez-en trois ; la première ligne est un exemple à remplacer.

| Critère | Mesure | Valeur cible | Comment vous le vérifierez |
| --- | --- | --- | --- |
| 1. Exactitude de l'analyse statique (F1) | Comparaison des imports, fonctions, classes, arguments, docstrings et routes API extraits par Python AST avec le relevé manuel de référence sur les ≥ 20 cas de test | 100 % sur le projet de référence (T3) ; seuil sur les 20 cas à fixer en S2-2 (d'ici le 20/11/2026) | Tests unitaires `pytest` sur l'analyseur AST (T3) et évaluation sur les 20 cas (T8) |
| 2. Qualité du `README.md` et exactitude de la documentation API sans hallucination (F2, F3) | Présence des sections attendues et absence de fichiers, fonctions ou endpoints API inventés par rapport au code réel sur les ≥ 20 cas de test | **0 fichier ou route API inventé** sur le projet de référence (T5) ; score sur les 20 cas à fixer en S2-2 (d'ici le 20/11/2026) | Inspection comparée avec le relevé manuel de référence et tests de validation Markdown (T5, T8) |
| 3. Temps de génération et robustesse du pipeline (F1–F3) | Durée en secondes entre le lancement de l'analyse et l'obtention des deux fichiers Markdown + rejet des archives ZIP invalides/chemins dangereux | Temps mesuré en secondes (cible exacte à fixer en S2-2 selon la machine locale exécutant Ollama) et 100 % des ZIP invalides rejetés (T4) | Chronométrage automatique lors de l'exécution des 20 cas de test et suite `pytest` sous GitHub Actions (T4, T7, T8) |

## 7. Répartition et planning sur 3 semaines

Un livrable par semaine, repéré par un tag Git. Précisez ce que chaque livrable veut dire pour votre projet.

| Semaine | Livrable attendu | Pour votre projet, concrètement | Responsable | Tag |
| --- | --- | --- | --- | --- |
| 1 | Cadrage, dépôt initialisé, squelette exécutable | **Jalon T1 (Mohammed) :** dépôt GitHub initialisé, environnement Python (`requirements.txt`, `.env.example`), structure du projet, squelette exécutable avec test `pytest`, livrables 1, 3, 4 et fiche S1.<br>**Jalon T2 (Zakaria) :** livrable 2, sélection des dépôts Python et vérification des licences, échantillon léger dans `data/sample/`. | **Mohammed Haitham Msika** (T1) et **Zakaria Elaimari** (T2) | `s1` |
| 2 | Version minimale qui fonctionne de bout en bout | **Jalons T3 & T5 (Mohammed) :** analyseur Python AST testé (imports, classes, fonctions, arguments, docstrings, routes) et intégration d'Ollama + Qwen 2.5 Coder 7B générant le `README.md` et la doc API sans inventer d'éléments absents.<br>**Jalon T4 (Zakaria) :** importation GitHub publique et extraction ZIP sécurisée via le backend FastAPI. | **Mohammed Haitham Msika** (T3, T5) et **Zakaria Elaimari** (T4) | `s2` |
| 3 | Application finale, documentation, compte rendu | **Jalon T7 (Mohammed) :** conteneurisation `Docker` / `Docker Compose`, workflow `GitHub Actions` et tests d'intégration du MVP.<br>**Jalons T6 & T8 (Zakaria) :** interface Streamlit sombre connectée à FastAPI (import, analyse, prévisualisation, téléchargement `.md`), exécution des 20 cas de test, mesure des 4 indicateurs, corrections et préparation de la soutenance (T8 planifiée jusqu'en semaine 4 du dossier). | **Mohammed Haitham Msika** (T7) et **Zakaria Elaimari** (T6, T8) | `v1.0.0` |

Répartition des responsabilités :

| Membre | Responsabilités sur les 3 semaines | Remplaçant en cas d'absence |
| --- | --- | --- |
| **Mohammed Haitham Msika** | Coordinateur du projet et consolidateur du pipeline. Rédaction des livrables 1 (descriptif), 3 (maquette) et 4 (pipeline) ; relecture du livrable 2. Responsable des tâches et jalons **T1** (dépôt GitHub, environnement Python, structure), **T3** (analyseur Python AST), **T5** (intégration Ollama + Qwen 2.5 Coder 7B pour générer README et doc API) et **T7** (Docker, Docker Compose, GitHub Actions, tests d'intégration). Responsable des push **S1-1, S1-3, S1-4 et S1-6**. | Zakaria Elaimari |
| **Zakaria Elaimari** | Rédaction du livrable 2 (dataset) ; relecture des livrables 1, 3 et 4. Responsable des tâches et jalons **T2** (sélection des 10 dépôts Python, vérification des licences, échantillon `data/sample/`), **T4** (importation GitHub et extraction ZIP sécurisée via le backend), **T6** (interface Streamlit sombre connectée à FastAPI) et **T8** (exécution des 20 cas de test, mesure des 4 indicateurs, corrections et préparation de la soutenance). Responsable des push **S1-2 et S1-5**. | Mohammed Haitham Msika |

### Répartition des push de la semaine 1 (S1-1 → S1-6)

Chaque push est développé sur une branche dédiée et fusionné dans `main` via une **Pull Request relue et approuvée par l'autre membre du binôme** :

| Push | Contenu attendu | Branche | Responsable (Auteur) | Relecteur PR | Tâche liée |
| --- | --- | --- | --- | --- | --- |
| **S1-1** Initialisation | `README.md` (titre, membres, sujet, numéro de catalogue), `.gitignore`, dossiers `src/`, `tests/`, `docs/`, `data/` | `s1-1-init` | **Mohammed Haitham Msika** | Zakaria Elaimari | T1 |
| **S1-2** Premier commit de chaque membre | Ajout de la ligne de chaque membre dans `docs/equipe.md` (nom, compte GitHub, rôle), poussé depuis son propre compte GitHub | `s1-2-equipe` | **Zakaria Elaimari** (depuis son propre compte GitHub) | Mohammed Haitham Msika | T1 / T2 |
| **S1-3** Environnement reproductible | `requirements.txt` aux versions figées, `.env.example` sans secret, commandes d'installation dans `README.md` | `s1-3-env` | **Mohammed Haitham Msika** | Zakaria Elaimari | T1 |
| **S1-4** Squelette exécutable | Point d'entrée exécutable dans `src/` et premier test dans `tests/` (`pytest -q` passe) | `s1-4-squelette` | **Mohammed Haitham Msika** | Zakaria Elaimari | T1 |
| **S1-5** Données et architecture | Échantillon léger dans `data/sample/` + manifeste `data/sample/repositories.md` (T2) ; schéma d'architecture et livrables dans `docs/` | `s1-5-donnees` | **Zakaria Elaimari** | Mohammed Haitham Msika | T2 |
| **S1-6** Fiche de la semaine 1 | `docs/suivi/fiche-semaine-1.md` complétée et pose du tag `s1` (`git push --tags`) | `s1-6-fiche` | **Mohammed Haitham Msika** | Zakaria Elaimari | T1 |

## 8. Travail réalisé en semaine 1

Chaque membre remplit sa ligne lui-même. Le lien pointe vers ses commits ou sa pull request sur GitHub.

| Membre | Ce que j'ai fait cette semaine | Lien vers mes commits | Temps passé (heures) |
| --- | --- | --- | --- |
| **Mohammed Haitham Msika** (compte GitHub : à compléter par Mohammed) | Réalisation de la tâche **T1** (préparation du dépôt GitHub, de l'environnement Python reproductible, de la structure du projet et du squelette exécutable : push S1-1, S1-3, S1-4, S1-6) ; rédaction du **Livrable 1** (`docs/semaine1/1-descriptif.md` : contexte, objectifs, scénarios, fonctionnalités F1–F3, composants techniques et hors périmètre) ; rédaction du **Livrable 3** (`docs/semaine1/3-maquette.md` : schéma d'architecture Mermaid, légende, maquette des 3 sections Streamlit et parcours utilisateur) ; rédaction et consolidation du **Livrable 4** (`docs/semaine1/4-pipeline.md` : répartition des tâches T1–T8, jalons hebdomadaires, diagramme de Gantt Mermaid et chemin critique) ; relecture du Livrable 2. | à compléter par Mohammed | à compléter par Mohammed |
| **Zakaria Elaimari** (compte GitHub : à remplir par Zakaria lui-même) | à remplir par Zakaria lui-même | à remplir par Zakaria lui-même | à remplir par Zakaria lui-même |

État du dépôt à la remise de la fiche :

- [ ] Dépôt créé, enseignant et tous les membres ajoutés
- [ ] README avec le titre, les membres, le sujet et les commandes d'installation (S1-1)
- [ ] Au moins un commit de chaque membre, depuis son propre compte (S1-2)
- [ ] `requirements.txt` installable sur un clone neuf, `.env.example` présent, aucun secret poussé (S1-3)
- [ ] Squelette exécutable et au moins un test qui passe (S1-4)
- [ ] Jeu d'essai et schéma d'architecture dans le dépôt (S1-5)
- [ ] Cette fiche poussée dans `docs/suivi/` et tag `s1` posé (S1-6)

## 9. Risques et points de blocage

| Risque ou blocage | Probabilité (faible, moyenne, forte) | Ce que vous ferez si cela arrive | Qui surveille |
| --- | --- | --- | --- |
| Dépôts GitHub publics indisponibles, licences non conformes ou présence de secrets dans les dépôts sélectionnés | Moyenne | Vérifier individuellement chaque licence (MIT, Apache 2.0, BSD), filtrer/exclure tout secret et utiliser l'alternative de repli définie au livrable 2.4 (projets Python fictifs représentatifs dans `data/sample/`). | Zakaria Elaimari (T2) |
| Hallucinations du modèle `Qwen 2.5 Coder 7B` (invention de fichiers ou de routes API absents du code) ou temps d'inférence élevé sous Ollama | Moyenne | S'appuyer exclusivement sur les structures extraites par Python AST (T3) avant d'appeler Ollama et vérifier par tests (T5) qu'aucun fichier ni endpoint absent n'est généré. | Mohammed Haitham Msika (T3, T5) |
| Archives ZIP invalides, trop volumineuses ou contenant des chemins dangereux (Zip Slip) lors de l'importation | Moyenne | Imposer une validation stricte à l'extraction (taille < 10 Mo, filtrage des extensions `.py`/`.md`/dépendances, rejet des chemins relatifs sortants `..`) avec tests dédiés en T4. | Zakaria Elaimari (T4) |

Question à poser à l'enseignant, s'il y en a une :
- Validation du périmètre retenu pour le MVP (analyse Python uniquement, modèle local Qwen 2.5 Coder 7B via Ollama sans RAG ni base vectorielle) et confirmation de la date exacte du gel pour la soutenance (calendrier sur 3 semaines de tags `s1`/`s2`/`v1.0.0` vs 4 semaines dans le dossier de lancement).

## 10. Engagements pour la semaine 2

Trois engagements au plus, chacun vérifiable dans le dépôt. Ils seront relus dans la fiche de la semaine 2.

| Engagement | Responsable | Comment on saura que c'est fait |
| --- | --- | --- |
| **1. Développer l'analyseur Python AST avec ses tests unitaires (T3) :** extraction automatique des imports, classes, fonctions, arguments, docstrings et routes API détectables sur les fichiers `.py`. | **Mohammed Haitham Msika** | Module AST livré dans `src/` et suite de tests `pytest -q` qui passe sur un projet Python de référence (push S2-1 fusionné par PR sur `main`). |
| **2. Développer l'importation GitHub publique et l'extraction ZIP sécurisée via le backend (T4) :** récupération d'un dépôt public ou d'une archive ZIP et filtrage des fichiers autorisés. | **Zakaria Elaimari** | Module d'ingestion livré dans `src/` et tests `pytest -q` prouvant l'import d'un dépôt/ZIP valide ainsi que le rejet des archives invalides ou des chemins dangereux (PR fusionnée sur `main`). |
| **3. Intégrer Ollama et Qwen 2.5 Coder 7B pour générer une première version du `README.md` et de la documentation API (T5) :** assemblage de bout en bout avec les sorties de T3 et T4. | **Mohammed Haitham Msika** | Sur un projet de référence de `data/sample/`, les deux documents Markdown sont générés et enregistrés sans inventer de fichiers ou de routes absents (tests verts sur `main`). |

## Cadre réservé à l'enseignant

| Rubrique | Barème | Note |
| --- | --- | --- |
| Cadrage : sujet, périmètre, critères mesurables (rubriques 2, 3 et 6) | 2 |  |
| Organisation : architecture, données, rôles, planning (rubriques 4, 5 et 7) | 1 |  |
| Preuves GitHub de la semaine 1, contribution de chaque membre (rubrique 8) | 1,5 |  |
| Risques et engagements pour la semaine 2 (rubriques 9 et 10) | 0,5 |  |
| **Total** | **5** |  |

Décision : sujet validé, ou fiche à reprendre avant le :

Commentaire :
