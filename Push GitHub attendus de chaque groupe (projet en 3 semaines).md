# Push GitHub attendus de chaque groupe (projet en 3 semaines)

Nov 16, 2026 · @Larhlimi

## Principe

Chaque groupe pousse 18 jalons sur son dépôt, six par semaine pendant les trois semaines du projet. Ils servent de preuve pour la partie « dépôt GitHub complet et documenté, avec contributions de chaque membre », notée 20 points sur 100.

Un push de la liste correspond à un ou plusieurs commits arrivés sur `main`, directement ou par une pull request fusionnée, qui apportent le contenu décrit. La liste est commune à tous les groupes : la section « Adapter la liste à votre projet » dit comment la lire selon votre sujet.

| Semaine | Objectif | Push | Tag de fin de semaine |
| --- | --- | --- | --- |
| 1 | Cadrer le projet et démarrer le dépôt | S1-1 à S1-6 | `s1` |
| 2 | Version minimale qui fonctionne de bout en bout | S2-1 à S2-6 | `s2` |
| 3 | Finir, vérifier, documenter, livrer | S3-1 à S3-6 | `v1.0.0` |

## Règles communes

- **Contribution de chacun.** Chaque membre est l'auteur principal d'au moins un push de la liste chaque semaine, depuis son propre compte GitHub. La contribution se lit dans l'historique du dépôt.
- **Messages de commit.** Une phrase à l'infinitif, précédée de l'identifiant du push : `S2-3 : ajouter la route principale et ses tests`.
- **Branches.** Une branche par push (`s2-3-api`), fusionnée dans `main` par une pull request relue par un autre membre.
- **`main` reste exécutable.** On ne fusionne pas quand les tests échouent.
- **Jamais dans le dépôt.** Le fichier `.env`, les clés d'API, l'environnement virtuel, les données personnelles, les gros fichiers de modèle.
- **Clé poussée par erreur.** Elle est remplacée, pas seulement supprimée : elle reste lisible dans l'historique.
- **Un tag par semaine.** `s1`, `s2`, puis `v1.0.0`, poussés avec `git push --tags`. L'évaluation de la semaine porte sur l'état du dépôt à ce tag.

## Semaine 1 : cadrer et démarrer (tag `s1`)

| Push | Contenu attendu | Preuve vérifiée |
| --- | --- | --- |
| **S1-1** Initialisation | README avec le titre, les membres, le sujet et son numéro de catalogue ; `.gitignore` ; dossiers `src/`, `tests/`, `docs/`, `data/` | Le dépôt s'ouvre sur un README lisible ; l'enseignant y a accès |
| **S1-2** Premier commit de chaque membre | Chacun ajoute sa ligne dans `docs/equipe.md` : nom, compte GitHub, rôle | Un commit par compte dans l'historique |
| **S1-3** Environnement reproductible | `requirements.txt` aux versions figées, `.env.example` sans secret, commandes d'installation dans le README | Installation réussie sur un clone neuf |
| **S1-4** Squelette exécutable | Un point d'entrée qui se lance et un premier test | `pytest -q` passe |
| **S1-5** Données et architecture | Jeu d'essai minimal dans `data/` (ou script qui le génère) ; schéma d'architecture dans `docs/` | Fichiers présents, schéma cohérent avec la fiche |
| **S1-6** Fiche de la semaine 1 | `docs/suivi/fiche-semaine-1.md` complétée, puis tag `s1` | Tag `s1` visible sur GitHub |

## Semaine 2 : version minimale de bout en bout (tag `s2`)

| Push | Contenu attendu | Preuve vérifiée |
| --- | --- | --- |
| **S2-1** Cœur du projet, première version | La fonction principale (agent, chaîne RAG ou modèle) répond sur un cas simple, avec ses tests | Tests du cœur verts ; un exemple d'appel dans le README |
| **S2-2** Jeu d'évaluation | 15 à 20 cas avec la réponse attendue, et un script qui calcule vos critères de réussite | Première mesure écrite dans `docs/evaluation.md` |
| **S2-3** API | Route de santé et route principale, entrées validées, erreurs au format stable, tests | Page `/docs` de l'API ; tests de l'API verts |
| **S2-4** Interface reliée à l'API | Un utilisateur fait le parcours complet de la version minimale | Capture d'écran dans `docs/` ; démonstration en séance |
| **S2-5** Qualité | Contrôles automatiques (tests, Ruff) lancés par l'intégration continue | Coche verte sur le dernier commit de `main` |
| **S2-6** Fiche de la semaine 2 | `docs/suivi/fiche-semaine-2.md`, README à jour (lancement en trois commandes), puis tag `s2` | Tag `s2` visible sur GitHub |

## Semaine 3 : finir, vérifier, livrer (tag `v1.0.0`)

| Push | Contenu attendu | Preuve vérifiée |
| --- | --- | --- |
| **S3-1** Fonctions finales et cas limites | Entrée vide ou trop longue, service externe indisponible, abstention quand la confiance est faible ; un test par cas | Tests des cas limites verts |
| **S3-2** Évaluation finale | Mesures sur le jeu d'évaluation, comparées aux critères de la fiche 1 ; limites connues | `docs/evaluation.md` à jour, chiffres reproductibles par le script |
| **S3-3** Exécution reproductible | Installation et lancement vérifiés sur un clone neuf ; aucune clé dans le dépôt | L'enseignant clone, installe et lance en suivant le README |
| **S3-4** Documentation finale | README complet : objectif, installation, lancement, exemples, limites ; `CHANGELOG.md` ; schéma d'architecture à jour | README suffisant pour un lecteur extérieur au groupe |
| **S3-5** Documents de fin de projet | Fiche de la semaine 3, compte rendu et support de soutenance dans `docs/` | Trois fichiers présents |
| **S3-6** Version finale | Tag `v1.0.0` et release GitHub avec ses notes de version | Release publiée ; l'application est évaluée dans cet état |

## Adapter la liste à votre projet

Les identifiants et les preuves ne changent pas ; le contenu de trois push dépend de votre sujet.

| Type de projet | Cœur (S2-1) | Jeu d'évaluation (S2-2) | Cas limites (S3-1) |
| --- | --- | --- | --- |
| Agent avec outils | Boucle de l'agent et deux outils | Tâches avec le résultat attendu | Outil en échec, demande hors sujet, boucle qui ne s'arrête pas |
| Questions sur des documents (RAG) | Indexation, recherche, réponse avec sa source | Questions avec le passage attendu | Question sans réponse dans les documents |
| Classification ou prédiction | Pipeline entraîné et fonction de prédiction | Jeu de test étiqueté | Texte vide, score faible, abstention |
| Plusieurs agents | Deux agents et leur protocole d'échange | Scénarios complets | Agent qui ne répond pas, désaccord entre agents |

Si votre application n'a pas d'API ou d'interface web (outil en ligne de commande, robot de discussion), les push S2-3 et S2-4 portent sur le point d'entrée équivalent : indiquez-le dans la fiche de la semaine 1, rubrique 4.

## Commandes utiles et contrôle avant chaque push

```bash
git pull                                  # partir du travail des autres
git switch -c s2-3-api                    # une branche par push
# ... votre travail ...
pytest -q                                 # les tests passent
git status                                # relire ce qui part
git add -A
git commit -m "S2-3 : ajouter la route principale et ses tests"
git push -u origin s2-3-api               # puis pull request vers main

# en fin de semaine, une fois tout fusionné :
git switch main
git pull
git tag s2
git push --tags
```

Avant chaque push :

- [ ] `git status` ne montre ni `.env`, ni clé, ni fichier de modèle
- [ ] Les tests passent sur votre poste
- [ ] Le message de commit commence par l'identifiant du push
- [ ] Le README dit toujours vrai : commandes d'installation et de lancement à jour
