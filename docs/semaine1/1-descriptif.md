# Livrable 1 : descriptif du projet mis à jour

**Rédacteur :** Mohammed Haitham Msika  
**Relecteur :** Zakaria Elaimari  
**Fichier :** `docs/semaine1/1-descriptif.md`

## 1.1 Contexte et problème

La documentation d'un projet logiciel est souvent rédigée manuellement et peut devenir incomplète ou obsolète lorsque le code évolue. Les développeurs doivent parcourir les fichiers source pour comprendre la structure du projet, identifier les fonctions, les classes et les points d'entrée de l'API, puis rédiger les documents correspondants. Cette tâche prend du temps et peut entraîner des oublis ou des descriptions qui ne correspondent plus au code réel.

## 1.2 Objectif

Développer un agent de documentation automatique qui analyse un projet Python fourni par URL GitHub ou fichier ZIP et génère un README ainsi qu'une documentation des API à l'aide de Python AST et du modèle Qwen 2.5 Coder 7B exécuté localement avec Ollama.

## 1.3 Utilisateurs cibles et scénario d'usage principal

**Utilisateurs cibles :** étudiants, développeurs Python et petites équipes qui souhaitent documenter rapidement leurs projets.

**Scénario principal :**
1. L'utilisateur ouvre l'application Streamlit.
2. Il fournit l'URL d'un dépôt GitHub public ou importe une archive ZIP contenant un projet Python.
3. L'application transmet le projet à l'API FastAPI.
4. Le backend récupère et vérifie les fichiers du projet.
5. Le module Python AST analyse les fichiers `.py` et extrait notamment les imports, fonctions, classes, arguments, docstrings et routes API détectables.
6. Les informations structurées sont transmises à Qwen 2.5 Coder 7B via Ollama pour produire les contenus documentaires.
7. L'utilisateur consulte le README et la documentation API dans l'interface.
8. L'utilisateur télécharge les fichiers générés au format Markdown.

## 1.4 Fonctionnalités du MVP

| N° | Fonctionnalité | Ce que l'utilisateur voit ou obtient | Priorité |
|---|---|---|---|
| F1 | Analyse automatique du code source Python | Une analyse de la structure du projet : fichiers Python, imports, fonctions, classes, paramètres, docstrings et éléments API détectés. | Indispensable |
| F2 | Génération automatique du README.md | Un README Markdown présentant le projet, son installation, son utilisation, ses dépendances et sa structure, à partir des informations disponibles. | Indispensable |
| F3 | Génération de documentation API | Une documentation Markdown des routes/endpoints et de leurs paramètres et réponses lorsqu'ils sont identifiables dans le code. | Indispensable |

**Limite de périmètre :** le MVP prend en charge le langage Python uniquement. La détection des routes API dépend des frameworks et conventions effectivement présents dans les projets analysés ; elle ne doit pas inventer des endpoints absents du code.

## 1.5 Services et composants techniques

| Service ou composant | Rôle dans le projet | Technologie choisie | Pourquoi ce choix |
|---|---|---|---|
| Modèle (LLM ou ML) | Rédiger les contenus documentaires à partir des informations extraites du code. | Qwen 2.5 Coder 7B | Modèle orienté programmation, adapté à l'analyse et à la génération de contenu technique. |
| Exécution du modèle | Exécuter le LLM localement. | Ollama | Permet une exécution locale et évite de dépendre d'une API LLM payante pour le MVP. |
| Analyse statique | Extraire les éléments structurels des fichiers Python avant l'appel au LLM. | Python AST | Fournit une représentation structurée du code et limite les erreurs d'interprétation du modèle. |
| Recherche ou mémoire (RAG, base vectorielle, SGBD) | Non nécessaire dans le MVP. Les informations utiles sont extraites directement des fichiers du projet. | Aucune base vectorielle prévue | Réduit la complexité et le temps d'implémentation sur quatre semaines. |
| Outils appelés par l'agent | Récupérer un dépôt public, extraire une archive et lire les fichiers autorisés du projet. | Git/GitHub et bibliothèque ZIP de Python | Couvre les deux modes d'entrée retenus : URL GitHub et fichier ZIP. |
| API | Exposer les opérations d'importation, d'analyse et de génération documentaire. | FastAPI | Fournit une API Python claire et facilite la séparation frontend/backend. |
| Interface | Importer un projet, lancer l'analyse, consulter et télécharger les résultats. | Streamlit | Permet de développer rapidement une interface de démonstration adaptée à un MVP IA. |
| Conteneur et intégration continue | Reproduire l'environnement et lancer les vérifications automatiquement. | Docker, Docker Compose, GitHub Actions | Facilite l'installation et automatise les tests à chaque modification. |
| Gestion du code | Versionner le code et organiser les contributions. | Git et GitHub | Permet le travail en branches, les pull requests et le suivi des tâches. |
| Formats de sortie | Fournir les documents générés. | Markdown (`.md`) | Format lisible, versionnable et compatible avec GitHub. |

## 1.6 Hors périmètre

- La prise en charge de langages autres que Python (Java, JavaScript, PHP, etc.).
- La génération ou la modification automatique du code source.
- La correction automatique des bugs ou la refactorisation du projet.
- L'analyse de dépôts privés nécessitant une authentification, pour la première version.
- L'analyse de fichiers binaires, d'images ou de documents PDF.
- L'entraînement ou le fine-tuning d'un modèle d'intelligence artificielle.
- La mise à jour automatique de la documentation à chaque commit ; l'utilisateur relance une analyse.
- Une base de données persistante, une base vectorielle ou un système RAG.
- Le déploiement public en production avec gestion multi-utilisateur.

## 1.7 Écart avec la fiche du catalogue

Le projet est cadré autour de trois fonctionnalités pour respecter la taille du binôme et le délai de quatre semaines : analyse du code Python, génération du README et génération de documentation API. Deux modes d'entrée sont prévus (URL GitHub publique et fichier ZIP). L'analyse statique par Python AST est ajoutée avant l'appel à Qwen afin de structurer les informations extraites. Le MVP utilise une interface Streamlit, une API FastAPI et un modèle local via Ollama. Les fonctionnalités non essentielles, comme le RAG, la base vectorielle et la prise en charge multi-langage, sont exclues pour maîtriser le périmètre.

**Critères d'acceptation**
- [x] Le problème et les utilisateurs sont compréhensibles sans le catalogue.
- [x] Le MVP comporte trois fonctionnalités, conformément à la taille de l'équipe.
- [x] Chaque fonctionnalité est démontrable.
- [x] Les composants techniques sont justifiés.
- [x] Le hors périmètre est défini.
