Compte rendu - Projet N°14 : Agent de documentation automatique de projets logiciels
================================================================================
Binôme : Msika Mohammed Haitham / Elaimari Zakaria - version décrite : DocuAgent AI 1.0.0

CONTENU
-------
main.tex                    document principal (préambule, page de garde, ordre des sections)
sections/*.tex              00_resume ... 10_conclusion, annexes
references.bib              bibliographie (biblatex + biber)
figures/                    graphiques matplotlib (PDF vectoriel)
figures/screens/            13 captures de l'interface (1600 x 900, 6/12/2026)
scripts/capture_screens.py  capture des 13 pages (Chrome/Edge headless, protocole CDP)
scripts/make_figures.py     graphiques à partir de evaluation/resultats/
evaluation/resultats/       sorties brutes dont viennent TOUS les chiffres du rapport

COMPILER
--------
rapport.pdf a été compilé le 6/12/2026 avec Tectonic 0.17.0 (moteur XeTeX) :
20 pages A4 annexes comprises, aucune erreur, aucune référence indéfinie,
2 lignes légèrement trop longues (3,7 pt dans le tableau de l'API, 8,3 pt dans
une entrée de la bibliographie). Le rendu visuel des pages n'a PAS pu être
inspecté (aucun outil d'affichage de PDF disponible) : le relire avant la remise.

  Option 1 - Tectonic : tectonic -X compile main.tex
  Option 2 - Overleaf : importer le ZIP, compilateur pdfLaTeX ou XeLaTeX.
  Option 3 - local (TeX Live ou MiKTeX) : latexmk -pdf main.tex
             ou : pdflatex main ; bibtex main ; pdflatex main ; pdflatex main

La bibliographie passe par biblatex avec backend=bibtex (biber non requis).
La compilation pdfLaTeX n'a pas été testée ; le nombre de pages peut varier
légèrement. Après tout ajout (logo, prénoms, textes à compléter), revérifier
que le document reste à 20 pages au plus.

Pour ajouter le logo : déposer figures/logo_emsi.png (le cadre "Logo EMSI" disparaît).

RÉGÉNÉRER LES FIGURES
---------------------
Depuis rapport_latex/, avec le Python du projet (matplotlib, websockets) :
  python scripts/make_figures.py
Captures (API sur :8000 et interface sur :5173 lancées, un projet importé) :
  python scripts/capture_screens.py --project <id_du_projet> --wait 7
Les captures ont été faites sur le projet de démonstration shop_api
(tests/fixtures/shop_api), id 5c6bebb0fa9d dans la base locale.

Attention : figures/screens/11_evaluation.png montre le premier essai d'évaluation
(délai de 120 s, 6 erreurs sur 7 pour le modèle de base). Elle n'est pas utilisée
dans le rapport ; la refaire si on veut l'ajouter.

ORIGINE DES CHIFFRES (evaluation/resultats/)
--------------------------------------------
pytest_sortie.txt                    74 tests réussis en 21,08 s
dataset_statistics.json, *_summary.json, split_report.json   dataset et pipeline
check_resources.json                 matériel : pas de CUDA, can_train = false
evaluation_static_vs_base.json       7 cas, static / ollama_base / finetuned (not_run)
predictions_static_vs_base.jsonl     réponses brutes des deux modes
evaluation_essai1_timeout120s.json   premier essai (6 dépassements sur 7)
evaluation_static_121.json           mode static sur les 121 cas de test
evaluation_journal.txt               progression de l'évaluation
git_log.txt, git_shortlog.txt        planning réalisé et contributions

À COMPLÉTER AVANT LA REMISE (en rouge dans le PDF)
--------------------------------------------------
- "Rédaction : [à compléter : prénom]" sous chacune des 10 sections
- Rôle principal de chaque membre (page de garde)
- Date de remise (page de garde)
- Logo EMSI (figures/logo_emsi.png)
- Taux de couverture des tests (pytest-cov non installé, aucune mesure)
- Cible de latence (tableau des critères, section 7)
- Évaluation humaine : aucune note saisie (section 7)
- Répartition réelle du travail, validée par les deux membres (section 9)
- Cause du retard des semaines 2 et 3 (section 9)
- Déclaration d'usage de l'IA de chaque membre (annexe D)

À VÉRIFIER (en orange dans le PDF)
----------------------------------
- Intitulé exact de la filière ; nom de l'enseignant ; compte GitHub de Zakaria
- Version 1.0.0 non committée au 6/12/2026 : committer avant la remise
- Accord de l'enseignant pour React au lieu de Streamlit (section 2)
- Part des spécifications du dataset relue par l'équipe (annexe D)
- references.bib : les liens n'ont pas été rouverts pendant la rédaction
