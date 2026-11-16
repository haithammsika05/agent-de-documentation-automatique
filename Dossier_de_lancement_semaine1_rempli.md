# Dossier de lancement (semaine 1)

**Projet : Agent de documentation automatique**  
**Équipe :** Mohammed Haitham Msika et Zakaria Elaimari  
**Date de préparation :** 9 novembre 2026  
**Durée prévisionnelle :** 4 semaines, du 9 novembre au 6 décembre 2026

---

## Mode d'emploi et répartition de l'équipe

Le projet est réalisé par un binôme. La répartition ci-dessous respecte le principe d'un rédacteur et d'un relecteur distincts pour chaque livrable. Mohammed Haitham Msika assure la coordination générale et la consolidation du pipeline, conformément au choix de l'équipe. Zakaria Elaimari contribue au pipeline en saisissant ses propres tâches et en relisant le livrable consolidé.

| Livrable | Rédacteur | Relecteur | Fichier dans le dépôt |
|---|---|---|---|
| 1. Descriptif du projet | Mohammed Haitham Msika | Zakaria Elaimari | `docs/semaine1/1-descriptif.md` |
| 2. Dataset | Zakaria Elaimari | Mohammed Haitham Msika | `docs/semaine1/2-dataset.md` + `data/sample/` |
| 3. Maquette globale | Mohammed Haitham Msika | Zakaria Elaimari | `docs/semaine1/3-maquette.md` + `docs/semaine1/img/` |
| 4. Pipeline des tâches | Mohammed Haitham Msika (consolidateur) | Zakaria Elaimari | `docs/semaine1/4-pipeline.md` |

**Coordinateur du projet :** Mohammed Haitham Msika.  
**Consolidateur du pipeline :** Mohammed Haitham Msika.  
**Contribution individuelle :** chaque membre saisit et suit ses propres tâches dans le pipeline et dans GitHub Issues.

---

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

---

# Livrable 2 : dataset

**Rédacteur :** Zakaria Elaimari  
**Relecteur :** Mohammed Haitham Msika  
**Fichiers :** `docs/semaine1/2-dataset.md` + `data/sample/`

## 2.1 Description

| Rubrique | Réponse |
|---|---|
| Nom et source (lien) | Corpus de projets Python issus de dépôts publics GitHub. Les 10 URL exactes seront consignées dans un manifeste `data/sample/repositories.md` après sélection et vérification. |
| Producteur ou propriétaire | Les auteurs et mainteneurs respectifs des dépôts GitHub sélectionnés. |
| Volume | Objectif : 10 repositories. Le nombre exact de fichiers, lignes de code et la taille totale seront mesurés après téléchargement ; ces valeurs ne sont pas encore vérifiées. |
| Format et structure | Fichiers `.py`, README éventuels, fichiers de dépendances (`requirements.txt`, `pyproject.toml`) et fichiers de licence. Les éléments non nécessaires à l'analyse seront exclus. |
| Langue et période couverte | Code principalement Python ; la langue des commentaires et README dépend de chaque dépôt. Pas de période temporelle imposée. |
| Licence et droits d'usage | Sélection limitée aux dépôts indiquant une licence MIT, Apache 2.0 ou BSD. La licence de chaque dépôt sera vérifiée individuellement et conservée avec les données. |
| Données personnelles ou sensibles, et traitement prévu | Aucun besoin de données personnelles. Les dépôts seront inspectés pour éviter de conserver des secrets, tokens, clés ou données personnelles ; tout élément sensible découvert sera exclu ou masqué. |
| Emplacement des données complètes | Dépôts sources accessibles sur GitHub ; copie de travail locale dans `data/` ou espace de travail non versionné si le volume le nécessite. Le dépôt Git du projet ne contiendra qu'un échantillon léger et les références/licences. |

**Échantillon de la semaine 1 :** déposer dans `data/sample/` un petit projet Python de démonstration fourni avec le prototype, puis ajouter au manifeste les dépôts GitHub retenus au fur et à mesure de leur vérification. L'échantillon ne doit pas dépasser 10 Mo.

## 2.2 Qualité constatée sur l'échantillon

La qualité réelle des dix repositories n'a pas encore été mesurée, car leur sélection définitive et leur téléchargement restent à effectuer. Lors de l'inspection, l'équipe vérifiera : fichiers manquants, erreurs de syntaxe Python, doublons, dépendances non documentées, docstrings absentes, structures inhabituelles et présence éventuelle de secrets ou de données sensibles. Les résultats seront consignés dans le manifeste du dataset.

## 2.3 Justification

| Fonctionnalité | Données utilisées | En quoi elles suffisent |
|---|---|---|
| F1 — Analyse du code | Fichiers `.py` des projets | Ils permettent d'extraire les imports, fonctions, classes, arguments, docstrings et structures de code avec Python AST. |
| F2 — Génération du README | Code Python, README existants et fichiers de dépendances disponibles | Ces éléments fournissent le nom, la structure, les dépendances et des informations utiles pour rédiger un README cohérent. |
| F3 — Documentation API | Fichiers Python contenant des routes, décorateurs, schémas et fonctions associées | Ils permettent de documenter les endpoints et leurs paramètres lorsqu'ils sont présents et détectables. |

## 2.4 Alternative de repli

Si GitHub ou certains dépôts deviennent indisponibles, l'équipe créera de petits projets Python fictifs représentatifs : un projet organisé en modules, un projet contenant des classes et fonctions documentées, et un petit projet exposant des routes API. Ces projets seront placés dans `data/sample/` et utilisés pour poursuivre le développement et les tests. Cette solution garantit des données accessibles, mais elle est moins représentative de la diversité et de la complexité de vrais projets maintenus en conditions réelles.

## 2.5 Jeu de test

L'équipe préparera au minimum 20 cas de test à partir des repositories retenus et des projets fictifs de repli. Les cas couvriront notamment : projet simple, projet multi-fichiers, fonctions avec paramètres, classes, docstrings présentes ou absentes, imports, dépendances, projet avec API détectable, projet sans API, archive ZIP invalide et dépôt GitHub inaccessible.

Les réponses attendues seront définies manuellement par les deux membres à partir de l'inspection du code source. Pour chaque cas, l'équipe comparera les éléments extraits et les documents générés avec le code réel.

**Indicateurs mesurés :**
- Exactitude de l'analyse du code : comparaison des fonctions, classes, imports et éléments API détectés avec un relevé de référence.
- Qualité du README généré : présence des sections attendues, cohérence avec le projet et absence d'informations inventées.
- Exactitude de la documentation API : comparaison des routes, paramètres et réponses documentés avec le code.
- Temps de génération : durée mesurée en secondes entre le lancement et l'obtention des documents.

**Critères d'acceptation**
- [ ] Un échantillon léger est présent dans `data/sample/` et s'ouvre sans erreur.
- [ ] Les licences MIT, Apache 2.0 ou BSD des dépôts retenus sont vérifiées individuellement.
- [ ] Les éventuels secrets et données personnelles sont exclus ou masqués.
- [x] Chaque fonctionnalité du MVP est reliée à des données nécessaires.
- [x] Une solution de repli est définie.
- [x] Un plan de jeu de test d'au moins 20 cas et ses indicateurs sont définis.
- [ ] Les dix URL GitHub et les volumes réels sont consignés après sélection.

---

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

---

# Livrable 4 : pipeline des tâches prévues

**Consolidateur :** Mohammed Haitham Msika  
**Relecteur :** Zakaria Elaimari  
**Fichier :** `docs/semaine1/4-pipeline.md`

Le coordinateur consolide le tableau et vérifie les dépendances. Chaque membre reste responsable de la saisie et du suivi de ses propres tâches. Les durées ci-dessous sont des estimations en jours de travail.

## 4.1 Liste des tâches

| ID | Tâche | Fonctionnalité | Responsable | Dépend de | Semaine | Terminée quand ? (critère vérifiable) |
|---|---|---|---|---|---|---|
| T1 | Préparer le dépôt GitHub, l'environnement Python et la structure du projet. | Socle technique | Mohammed Haitham Msika | Aucune | 1 | Le dépôt contient l'arborescence initiale, les dépendances et les instructions d'installation ; l'application démarre localement. |
| T2 | Sélectionner les repositories Python, vérifier les licences et préparer l'échantillon. | Dataset / F1 | Zakaria Elaimari | Aucune | 1 | Le manifeste contient les références des dépôts vérifiés et un échantillon Python léger est présent dans `data/sample/`. |
| T3 | Développer l'analyseur Python AST. | F1 | Mohammed Haitham Msika | T1 | 2 | Des tests démontrent l'extraction correcte des imports, fonctions, classes, arguments et docstrings d'un projet de référence. |
| T4 | Développer l'importation GitHub et l'extraction ZIP sécurisée via le backend. | F1 | Zakaria Elaimari | T1, T2 | 2 | Un dépôt public et une archive ZIP de test sont récupérés/extraits ; les archives invalides ou chemins dangereux sont rejetés. |
| T5 | Intégrer Ollama et Qwen 2.5 Coder 7B pour générer le README et la documentation API. | F2, F3 | Mohammed Haitham Msika | T3, T4 | 2 | Sur un projet de référence, les deux documents Markdown sont générés et enregistrés sans inventer de fichiers ou routes absents. |
| T6 | Développer l'interface Streamlit sombre et connecter les opérations à FastAPI. | F1, F2, F3 | Zakaria Elaimari | T4, T5 | 3 | L'utilisateur peut importer un projet, lancer l'analyse, visualiser les résultats et télécharger les deux documents. |
| T7 | Ajouter Docker/Docker Compose, GitHub Actions et les tests d'intégration du MVP. | Socle technique / F1-F3 | Mohammed Haitham Msika | T5, T6 | 3 | Les images se construisent et le workflow GitHub Actions exécute les tests avec succès ; le MVP est démontrable. |
| T8 | Exécuter les 20 cas de test, mesurer les indicateurs, corriger les anomalies et préparer la soutenance. | F1, F2, F3 | Zakaria Elaimari | T2, T7 | 4 | Le rapport de test contient les résultats des 20 cas, les mesures des quatre indicateurs et la liste des limites connues ; le code est gelé. |

**Charge prévisionnelle :** 8 jours de travail pour Mohammed Haitham Msika (T1, T3, T5, T7) et 8 jours pour Zakaria Elaimari (T2, T4, T6, T8). L'estimation est équilibrée ; elle sera ajustée selon les résultats et les difficultés réelles.

## 4.2 Jalons hebdomadaires

| Semaine | Période | Jalon démontrable | Tâches qui y mènent |
|---|---|---|---|
| 1 | 9–15 novembre 2026 | Dossier de lancement, dépôt initial, environnement et échantillon de données préparés. | T1, T2 |
| 2 | 16–22 novembre 2026 | Analyseur AST, importation des projets et première génération documentaire testés côté backend. | T3, T4, T5 |
| 3 | 23–29 novembre 2026 | MVP complet : interface Streamlit, API FastAPI, génération README/API, Docker et CI fonctionnels. | T6, T7 |
| 4 | 30 novembre–6 décembre 2026 | Résultats mesurés, corrections finales, code gelé et soutenance préparée. | T8 |

## 4.3 Vue chronologique — diagramme de Gantt

```mermaid
gantt
    title Planning du projet — Agent de documentation automatique
    dateFormat YYYY-MM-DD
    axisFormat %d/%m

    section Semaine 1
    T1 Dépôt et environnement           :t1, 2026-11-09, 2d
    T2 Dataset et vérification licences :t2, 2026-11-11, 2d

    section Semaine 2
    T3 Analyseur Python AST             :t3, 2026-11-16, 2d
    T4 Import GitHub et ZIP             :t4, 2026-11-18, 2d
    T5 Intégration Ollama et génération :t5, 2026-11-20, 2d

    section Semaine 3
    T6 Interface Streamlit              :t6, 2026-11-23, 2d
    T7 Docker et GitHub Actions          :t7, 2026-11-25, 2d

    section Semaine 4
    T8 Tests, mesures et soutenance      :t8, 2026-11-30, 2d
```

**Remarque calendrier :** les tâches sont estimées en jours de travail et planifiées dans les quatre semaines du 9 novembre au 6 décembre 2026. Les dates exactes pourront être ajustées en fonction du calendrier de cours et des disponibilités de l'équipe.

## 4.4 Chemin critique et charge

- **Chaîne de tâches critique :** T1 → T3 → T5 → T6 → T7 → T8. Un retard sur ces tâches peut retarder la démonstration du MVP et la préparation de la soutenance.
- **Dépendance dataset/importation :** T2 → T4 → T5 ; la sélection des dépôts et la disponibilité de l'échantillon doivent être vérifiées tôt.
- **Charge Mohammed Haitham Msika :** 8 jours estimés (T1, T3, T5, T7).
- **Charge Zakaria Elaimari :** 8 jours estimés (T2, T4, T6, T8).
- **Écart de charge estimé :** 0 jour.

**Critères d'acceptation**
- [x] Aucune tâche ne dépasse deux jours estimés.
- [x] Chaque fonctionnalité du MVP est couverte par au moins une tâche.
- [x] Chaque tâche possède un critère de fin vérifiable.
- [x] Le MVP est planifié comme complet au plus tard à la fin de la semaine 3.
- [x] La charge prévisionnelle est équilibrée entre les deux membres.
- [ ] Les issues GitHub correspondantes sont créées et liées aux tâches.
- [ ] Chaque membre a saisi ses propres tâches dans GitHub Issues ou GitHub Projects.

---

## Remise et décision de l'enseignant

### Checklist de remise (coordinateur)

- [ ] `docs/semaine1/README.md` avec la répartition des rédacteurs et relecteurs.
- [ ] Les quatre livrables sont fusionnés sur la branche principale, chacun par une pull request approuvée par son relecteur.
- [ ] Un échantillon de données est présent dans `data/sample/` et s'ouvre sans erreur.
- [ ] Le schéma Mermaid s'affiche correctement et les maquettes/captures sont déposées dans `docs/semaine1/img/`.
- [ ] Les issues GitHub sont créées pour les tâches du pipeline.
- [ ] L'étiquette `semaine1-remis` est posée et l'enseignant est prévenu.

### Décision de l'enseignant (à remplir par l'enseignant)

| Critère | Type | Respecté | Commentaire |
|---|---|---|---|
| Données accessibles et échantillon présent (L2) | Bloquant | ☐ | |
| MVP réaliste en 4 semaines pour cette taille d'équipe (L1, L4) | Bloquant | ☐ | |
| Livrables répartis, chacun avec un rédacteur et un relecteur distincts | Bloquant | ☐ | |
| Licence et données personnelles traitées (L2) | Bloquant | ☐ | |
| Architecture cohérente avec les fonctionnalités (L1, L3) | À améliorer | ☐ | |
| Écrans couvrant tout le MVP (L3) | À améliorer | ☐ | |
| Tâches courtes, critères de fin vérifiables, charge équilibrée (L4) | À améliorer | ☐ | |
| Alternative de repli et jeu de test définis (L2) | À améliorer | ☐ | |

**Décision :** ☐ Validé  ☐ À reprendre  ☐ Refusé (changement de sujet)

**Date et visa :** ______________________________________

**Lien avec l'évaluation :** ce dossier sert de référence pour le critère P1 (respect du cadrage), alimente P3 (jeu de test et indicateurs) et P7 (pipeline et suivi). La répartition, les contributions et les pull requests de chaque membre constituent des preuves de contribution individuelle.

---

## Points restant à compléter avant remise définitive

1. Sélectionner réellement les dix repositories GitHub et ajouter leurs URL, licences et tailles dans `data/sample/repositories.md` ou le manifeste prévu.
2. Vérifier le contenu du dossier `data/sample/` et y déposer l'échantillon léger du projet.
3. Produire les maquettes/captures d'écran et les déposer dans `docs/semaine1/img/`.
4. Créer les huit issues GitHub et les pull requests des quatre livrables.
5. Vérifier que les tâches et dates correspondent au calendrier réel de l'équipe et aux consignes de l'enseignant.

