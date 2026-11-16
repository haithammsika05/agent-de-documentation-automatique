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
