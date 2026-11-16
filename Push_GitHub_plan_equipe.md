# Plan des Push GitHub — Agent de documentation automatique

**Dépôt GitHub :** `https://github.com/haithammsika05/agent-de-documentation-automatique.git`  
**Équipe :** Mohammed Haitham Msika (coordinateur, T1, T3, T5, T7) et Zakaria Elaimari (T2, T4, T6, T8)

---

## 1. Règles de fonctionnement du binôme sur GitHub

- **Une branche par push :** chaque push est préparé sur une branche dédiée (ex. `s1-1-init`, `s1-2-equipe`, `s1-3-env`…).
- **Pull Request systématique :** chaque branche est fusionnée dans `main` via une **Pull Request (PR) relue et approuvée par l'autre membre du binôme** :
  - Push de **Mohammed Haitham Msika** → PR relue et approuvée par **Zakaria Elaimari**.
  - Push de **Zakaria Elaimari** → PR relue et approuvée par **Mohammed Haitham Msika**.
- **Format obligatoire des messages de commit :** identifiant du push suivi de deux-points et d'un verbe à l'infinitif (ex. `S1-1 : initialiser le dépôt et la structure du projet`).
- **Exécutabilité de `main` :** on ne fusionne jamais une PR si `pytest -q` échoue.
- **Fichiers interdits dans Git :** `.env`, clés/tokens d'API, environnement virtuel (`.venv/`, `venv/`), cache Python (`__pycache__/`), données personnelles et poids de modèles LLM.

---

## 2. Semaine 1 : cadrer et démarrer (tag `s1`)

Répartition selon vos consignes :
- **Mohammed Haitham Msika (T1 + Livrables 1, 3, 4) :** `S1-1`, `S1-3`, `S1-4`, `S1-6` (+ pose du tag `s1`).
- **Zakaria Elaimari (T2 + Livrable 2) :** `S1-2` (son premier commit depuis son propre compte GitHub), `S1-5` (données & échantillon liés à T2).

| Push | Contenu attendu dans le dépôt | Fichiers concernés | Branche | Responsable (Auteur) | Relecteur PR | Message de commit attendu | Preuve vérifiée |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **S1-1** Initialisation | `README.md` avec titre, membres, sujet et numéro de catalogue ; `.gitignore` ; arborescence initiale et livrables de cadrage de Mohammed (L1, L3, L4) | `README.md`, `.gitignore`, `src/.gitkeep`, `tests/.gitkeep`, `docs/semaine1/1-descriptif.md`, `docs/semaine1/3-maquette.md`, `docs/semaine1/4-pipeline.md`, `data/.gitkeep` | `s1-1-init` | **Mohammed Haitham Msika** (T1) | Zakaria Elaimari | `S1-1 : initialiser le dépôt, la structure du projet et le README` | Le dépôt s'ouvre sur un README lisible ; l'enseignant y a accès |
| **S1-2** Premier commit de chaque membre | Chacun a sa ligne dans `docs/equipe.md` (nom, compte GitHub, rôle). Zakaria pousse son commit depuis son propre compte GitHub | `docs/equipe.md` | `s1-2-equipe` | **Zakaria Elaimari** (depuis son propre compte GitHub) | Mohammed Haitham Msika | `S1-2 : ajouter les membres et rôles dans docs/equipe.md` | Un commit par compte GitHub visible dans l'historique |
| **S1-3** Environnement reproductible | Dépendances aux versions figées, fichier d'exemple de variables d'environnement sans secret, instructions d'installation dans le `README.md` | `requirements.txt`, `.env.example`, `README.md` | `s1-3-env` | **Mohammed Haitham Msika** (T1) | Zakaria Elaimari | `S1-3 : ajouter requirements.txt, .env.example et les instructions d'installation` | Installation réussie sur un clone neuf (`pip install -r requirements.txt`) |
| **S1-4** Squelette exécutable | Point d'entrée minimal qui se lance sans erreur et premier test unitaire fonctionnel | `src/__init__.py`, `src/main.py` (ou `src/api/app.py`), `tests/test_smoke.py` | `s1-4-squelette` | **Mohammed Haitham Msika** (T1) | Zakaria Elaimari | `S1-4 : ajouter le squelette exécutable et le premier test pytest` | `pytest -q` passe |
| **S1-5** Données et architecture | Jeu d'essai léger (< 10 Mo) dans `data/sample/`, manifeste des dépôts, livrable 2 (dataset) et schéma d'architecture dans `docs/` | `data/sample/`, `data/sample/repositories.md`, `docs/semaine1/2-dataset.md`, `docs/architecture.md` (ou `.png`) | `s1-5-donnees` | **Zakaria Elaimari** (T2) | Mohammed Haitham Msika | `S1-5 : ajouter l'échantillon de données, le livrable dataset et le schéma d'architecture` | Fichiers présents dans `data/sample/` et `docs/`, schéma cohérent avec la fiche |
| **S1-6** Fiche de la semaine 1 | Fiche de suivi complétée par les deux membres, puis pose du tag `s1` sur `main` après fusion | `docs/suivi/fiche-semaine-1.md` + tag Git `s1` | `s1-6-fiche` | **Mohammed Haitham Msika** (T1) | Zakaria Elaimari | `S1-6 : ajouter la fiche de suivi de la semaine 1` | Fichier présent et tag `s1` visible sur GitHub |

---

## 3. Semaine 2 : version minimale de bout en bout (tag `s2`)

Adaptation des push S2-1 à S2-6 au projet selon les tâches **T3, T5 (Mohammed)** et **T4, T2/évaluation, T6 (Zakaria)** :

| Push | Contenu adapté au projet | Tâche liée | Branche | Responsable (Auteur) | Relecteur PR | Message de commit type | Preuve vérifiée |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **S2-1** Cœur du projet, première version | Analyseur Python AST (`T3`) + première intégration d'Ollama / Qwen 2.5 Coder 7B (`T5`) générant `README.md` et doc API sur un projet simple, avec tests unitaires | **T3, T5** | `s2-1-coeur-ast-llm` | **Mohammed Haitham Msika** | Zakaria Elaimari | `S2-1 : ajouter l'analyseur Python AST et la génération via Ollama avec leurs tests` | Tests du cœur (`pytest -q`) verts ; exemple d'appel dans `README.md` |
| **S2-2** Jeu d'évaluation | Préparation des 20 cas de test à partir des dépôts retenus/projets de repli, script de mesure des indicateurs et première mesure dans `docs/evaluation.md` | **T2 / T8** | `s2-2-evaluation` | **Zakaria Elaimari** | Mohammed Haitham Msika | `S2-2 : ajouter les 20 cas d'évaluation et le script de mesure` | Première mesure écrite dans `docs/evaluation.md` |
| **S2-3** API | Backend FastAPI : route de santé (`/health`), routes d'importation GitHub/ZIP sécurisée (`T4`) et d'analyse/génération, validation des entrées et tests API | **T4** | `s2-3-api` | **Zakaria Elaimari** | Mohammed Haitham Msika | `S2-3 : ajouter l'import GitHub/ZIP sécurisé et les routes FastAPI avec leurs tests` | Page `/docs` de FastAPI fonctionnelle ; tests de l'API verts |
| **S2-4** Interface reliée à l'API | Première version de l'interface Streamlit reliée à FastAPI permettant de faire le parcours complet de la version minimale | **T6 (base)** | `s2-4-interface` | **Zakaria Elaimari** | Mohammed Haitham Msika | `S2-4 : connecter l'interface Streamlit à l'API FastAPI pour le parcours minimal` | Capture d'écran dans `docs/` ; démonstration du parcours complet |
| **S2-5** Qualité | Conteneurisation et workflow GitHub Actions lançant automatiquement les tests `pytest` et le linter (`ruff`) à chaque push/PR | **T7 (CI)** | `s2-5-qualite-ci` | **Mohammed Haitham Msika** | Zakaria Elaimari | `S2-5 : configurer GitHub Actions pour exécuter pytest et ruff` | Coche verte GitHub Actions sur le dernier commit de `main` |
| **S2-6** Fiche de la semaine 2 | `docs/suivi/fiche-semaine-2.md` complétée, `README.md` mis à jour (lancement en 3 commandes), puis pose du tag `s2` | **Suivi S2** | `s2-6-fiche` | **Mohammed Haitham Msika** | Zakaria Elaimari | `S2-6 : ajouter la fiche de suivi de la semaine 2 et mettre à jour le README` | Tag `s2` visible sur GitHub |

---

## 4. Semaine 3 : finir, vérifier, livrer (tag `v1.0.0`)

Adaptation des push S3-1 à S3-6 selon les tâches **T7 (Mohammed)** et **T6, T8 (Zakaria)** :

| Push | Contenu adapté au projet | Tâche liée | Branche | Responsable (Auteur) | Relecteur PR | Message de commit type | Preuve vérifiée |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **S3-1** Fonctions finales et cas limites | Finalisation de l'interface Streamlit sombre (3 sections + téléchargement `.md`) et gestion des cas limites (ZIP invalide/Zip Slip, dépôt inaccessible, fichier Python vide ou erreur de syntaxe, Ollama indisponible, projet sans API) avec un test par cas | **T6, T4, T5** | `s3-1-cas-limites` | **Zakaria Elaimari** (avec appui backend de Mohammed) | Mohammed Haitham Msika | `S3-1 : finaliser l'interface Streamlit et gérer les cas limites avec leurs tests` | Tests des cas limites verts |
| **S3-2** Évaluation finale | Exécution des 20 cas de test, mesure finale des 4 indicateurs (exactitude AST, qualité README, exactitude doc API, temps de génération) et liste des limites connues dans `docs/evaluation.md` | **T8** | `s3-2-eval-finale` | **Zakaria Elaimari** | Mohammed Haitham Msika | `S3-2 : publier les résultats finaux sur les 20 cas de test dans docs/evaluation.md` | `docs/evaluation.md` à jour, chiffres reproductibles |
| **S3-3** Exécution reproductible | Finalisation de `Dockerfile`, `docker-compose.yml` et des tests d'intégration du MVP ; vérification de l'installation et du lancement sur un clone neuf sans secret | **T7** | `s3-3-docker-repro` | **Mohammed Haitham Msika** | Zakaria Elaimari | `S3-3 : finaliser Docker, Docker Compose et les tests d'intégration` | L'enseignant clone, installe et lance en suivant le README |
| **S3-4** Documentation finale | `README.md` complet (objectif, installation, lancement, exemples, limites), `CHANGELOG.md` et schéma d'architecture à jour | **T7 / Doc** | `s3-4-doc-finale` | **Mohammed Haitham Msika** | Zakaria Elaimari | `S3-4 : compléter le README final, le CHANGELOG et le schéma d'architecture` | README suffisant pour un lecteur extérieur |
| **S3-5** Documents de fin de projet | `docs/suivi/fiche-semaine-3.md`, compte rendu final et support de soutenance déposés dans `docs/` | **T8 / Suivi** | `s3-5-docs-fin` | **Zakaria Elaimari** & **Mohammed Haitham Msika** | Croisé | `S3-5 : ajouter la fiche de suivi S3, le compte rendu et le support de soutenance` | Trois fichiers présents dans `docs/` |
| **S3-6** Version finale | Gel du code, pose du tag `v1.0.0` et publication de la release GitHub avec notes de version | **Coordination** | `main` (tag) | **Mohammed Haitham Msika** | Zakaria Elaimari | `S3-6 : préparer la version finale v1.0.0` | Tag `v1.0.0` et release GitHub publiés |

---

## 5. Commandes Git exactes à exécuter en Semaine 1 (pour Mohammed)

### Étape 0 : Initialiser le dépôt local et le relier à GitHub
```bash
git init
git branch -M main
git remote add origin https://github.com/haithammsika05/agent-de-documentation-automatique.git
```

### Push S1-1 (Mohammed → relu par Zakaria)
```bash
git switch -c s1-1-init
# Créer README.md, .gitignore, src/, tests/, data/, et docs/semaine1/ (livrables 1, 3, 4 + docs/equipe.md initial avec votre ligne)
git status
git add -A
git commit -m "S1-1 : initialiser le dépôt, la structure du projet et le README"
git push -u origin s1-1-init
# -> Ouvrir la Pull Request s1-1-init vers main sur GitHub et demander la relecture de Zakaria
```

### Push S1-2 (Zakaria depuis son compte → relu par Mohammed)
*(À exécuter par Zakaria sur son poste avec son compte GitHub)* :
```bash
git clone https://github.com/haithammsika05/agent-de-documentation-automatique.git
cd agent-de-documentation-automatique
git switch -c s1-2-equipe
# Zakaria ajoute sa ligne dans docs/equipe.md (nom, compte GitHub, rôle)
git add docs/equipe.md
git commit -m "S1-2 : ajouter la ligne de Zakaria Elaimari dans docs/equipe.md"
git push -u origin s1-2-equipe
# -> Zakaria ouvre la PR vers main, Mohammed la relit et la fusionne
```

### Push S1-3 (Mohammed → relu par Zakaria)
```bash
git switch main
git pull origin main
git switch -c s1-3-env
# Créer requirements.txt (versions figées), .env.example et compléter la section Installation du README.md
git status
git add requirements.txt .env.example README.md
git commit -m "S1-3 : ajouter requirements.txt, .env.example et les commandes d'installation"
git push -u origin s1-3-env
# -> Ouvrir la PR vers main et la faire valider par Zakaria
```

### Push S1-4 (Mohammed → relu par Zakaria)
```bash
git switch main
git pull origin main
git switch -c s1-4-squelette
# Créer le point d'entrée minimal dans src/ et un premier test dans tests/
pytest -q
git status
git add src/ tests/
git commit -m "S1-4 : ajouter le squelette exécutable et le premier test pytest"
git push -u origin s1-4-squelette
# -> Ouvrir la PR vers main et la faire valider par Zakaria
```

### Push S1-5 (Zakaria → relu par Mohammed)
*(À exécuter par Zakaria sur la branche `s1-5-donnees` : ajout de `data/sample/`, `data/sample/repositories.md`, `docs/semaine1/2-dataset.md` et schéma d'architecture dans `docs/`, commit `S1-5 : ajouter l'échantillon de données et le schéma d'architecture`, puis PR relue par Mohammed).*

### Push S1-6 et tag `s1` (Mohammed → relu par Zakaria)
```bash
git switch main
git pull origin main
git switch -c s1-6-fiche
# Vérifier que docs/suivi/fiche-semaine-1.md est complet (lignes de Mohammed et Zakaria remplies, cases cochées)
pytest -q
git status
git add docs/suivi/fiche-semaine-1.md
git commit -m "S1-6 : ajouter la fiche de suivi de la semaine 1"
git push -u origin s1-6-fiche
# -> Ouvrir la PR vers main et la faire valider/fusionner par Zakaria

# Une fois la PR S1-6 fusionnée dans main :
git switch main
git pull origin main
git tag s1
git tag semaine1-remis
git push --tags
```

---

## 6. Contrôle obligatoire avant chaque push

- [ ] `git status` ne montre ni `.env`, ni clé d'API, ni dossier `.venv/`, ni fichier de modèle.
- [ ] `pytest -q` passe sans erreur sur le poste local.
- [ ] Le message de commit commence exactement par l'identifiant du push (`S1-1 : ...`, `S1-3 : ...`, etc.) suivi d'un verbe à l'infinitif.
- [ ] Le `README.md` indique des commandes d'installation et de lancement exactes et à jour.
- [ ] Chaque push passe par une branche dédiée et une Pull Request relue par l'autre membre du binôme.
