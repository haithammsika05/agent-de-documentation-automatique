Compte rendu - Projet N°14 : Agent de documentation automatique de projets logiciels
================================================================================
Binôme : Msika Mohammed Haitham / Elaimari Zakaria - version décrite : DocuAgent AI 1.0.0

CONTENU
-------
main.tex                    document principal (préambule, style, page de garde, ordre des sections)
sections/*.tex              00_resume (remerciements + résumé) ... 10_conclusion, annexes
references.bib              bibliographie (biblatex, backend bibtex)
figures/                    graphiques matplotlib (PDF vectoriel) et logo_emsi.png
figures/screens/            13 captures de l'interface (1600 x 900, 6/12/2026), toutes dans le rapport
scripts/capture_screens.py  capture des 13 pages (Chrome/Edge headless, protocole CDP)
scripts/make_figures.py     graphiques à partir de evaluation/resultats/
evaluation/resultats/       sorties brutes dont viennent TOUS les chiffres du rapport

STYLE
-----
La mise en page reprend celle du compte rendu d'exemple du module : double cadre et
logo en page de garde, en-tête « noms / titre », table des matières sur une page,
légendes « TABLEAU n – », « FIGURE n – » et « EXTRAIT n – » en petites capitales,
« Rédaction : » sous chaque section, annexes A à C (installation, cas évalués,
déclaration d'usage de l'IA). Les captures sont en demi-largeur (figures 4 à 6) ;
la macro \ecran de main.tex coupe la barre latérale, \ecran* la garde.

COMPILER
--------
« rapport docuagent.pdf » a été compilé le 6/12/2026 avec Tectonic 0.17.0 (moteur XeTeX) :
20 pages A4 annexes comprises, aucune erreur, aucun « ?? » dans le PDF,
2 lignes légèrement trop longues (3,7 pt dans le tableau de l'API, 8,3 pt dans
une entrée de la bibliographie). Les pages ont été rendues en images et relues.

  Option 1 - Tectonic : tectonic -X compile main.tex   (produit main.pdf, à renommer
             en « rapport docuagent.pdf »)
  Option 2 - Overleaf : importer le ZIP, compilateur XeLaTeX.
  Option 3 - local (TeX Live ou MiKTeX) : latexmk -xelatex main.tex

La compilation pdfLaTeX n'a pas été testée. Après une modification, revérifier
que le document reste à 20 pages au plus.

RÉGÉNÉRER LES FIGURES
---------------------
Depuis rapport_latex/, avec le Python du projet (matplotlib, websockets) :
  python scripts/make_figures.py
Captures (API sur :8000 et interface sur :5173 lancées, un projet importé) :
  python scripts/capture_screens.py --project <id_du_projet> --wait 7
Les captures ont été faites sur le projet de démonstration shop_api
(tests/fixtures/shop_api), id 5c6bebb0fa9d dans la base locale.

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

INFORMATIONS REMPLIES SANS SOURCE DANS LE DÉPÔT (À VÉRIFIER)
------------------------------------------------------------
- Filière « Génie IA-DATA » et enseignant « Abderrahim Larhlimi » : repris du
  compte rendu d'exemple du même module.
- Date de remise : 07/12/2026.
- Rôles principaux (page de garde) : « Backend, LLM et dataset » pour Haitham,
  « Analyse d'API, interface et évaluation » pour Zakaria, d'après git shortlog.
- « Rédaction : » de chaque section : sections 1 à 4 et 8 à Haitham, 6 et 7 à
  Zakaria, 5, 9 et 10 aux deux.
- Remerciements (avant le résumé).
- Logo EMSI : extrait de la page de garde du compte rendu d'exemple.
- references.bib : les liens n'ont pas été rouverts pendant la rédaction.
