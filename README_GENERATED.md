# backend

## Présentation

Ce document présente la documentation automatique du projet **backend**.

La documentation a été générée par **DocuGenius AI**, un agent intelligent de documentation automatique.

## Technologies et analyse

- Langage analysé : Python
- Analyse statique : Python AST
- Documentation : Markdown
- Détection des fonctions et classes
- Détection des endpoints API

## Arborescence du projet

```text
app/
app/analyzer/
app/analyzer/__init__.py
app/analyzer/api_analyzer.py
app/analyzer/architecture_analyzer.py
app/analyzer/change_detector.py
app/analyzer/python_analyzer.py
app/generator/
app/generator/__init__.py
app/generator/api_documentation_generator.py
app/generator/pdf_report_generator.py
app/generator/pdf_report_generator_backup.py
app/generator/readme_generator.py
app/main.py
app/schemas.py
check_openai_connection.py
tests/
tests/test_analyzer.py
```

## Résultat de l'analyse

| Indicateur | Résultat |
|---|---:|
| Fichiers analysés | 14 |
| Fichiers analysés avec succès | 14 |
| Fichiers avec erreurs | 0 |
| Fonctions détectées | 54 |
| Classes détectées | 3 |

## Fonctions détectées

### Fichier : `main.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `validate_project_path` | 75 | project_path | Normale | Vérifie que le chemin du projet existe et correspond à un dossier. |
| `safe_extract_zip` | 95 | zip_file, destination | Normale | Extrait une archive ZIP en vérifiant les chemins et les limites. |
| `home` | 154 | Aucun | Normale | Non documentée |
| `health` | 162 | Aucun | Normale | Non documentée |
| `analyze` | 174 | request | Normale | Non documentée |
| `analyze_apis` | 203 | request | Normale | Non documentée |
| `generate_readme_endpoint` | 234 | request | Normale | Non documentée |
| `generate_api_docs` | 316 | request | Normale | Non documentée |
| `upload_project` | 360 | file | Asynchrone | Non documentée |
| `generate_pdf_report` | 456 | request | Normale | Non documentée |
| `download_readme` | 517 | Aucun | Normale | Non documentée |
| `download_report` | 540 | Aucun | Normale | Non documentée |
| `generate_architecture_endpoint` | 560 | request | Normale | Non documentée |
| `detect_project_changes` | 598 | request | Normale | Non documentée |
| `auto_update_documentation` | 628 | request | Normale | Non documentée |

### Fichier : `test_analyzer.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `test_python_analyzer_detects_project` | 12 | tmp_path | Normale | Non documentée |
| `test_api_analyzer_detects_fastapi_route` | 28 | tmp_path | Normale | Non documentée |
| `test_architecture_analyzer_detects_module` | 48 | tmp_path | Normale | Non documentée |
| `test_architecture_document_is_generated` | 63 | tmp_path | Normale | Non documentée |

### Fichier : `api_analyzer.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `analyze_api_file` | 15 | file_path | Normale | Non documentée |
| `analyze_project_apis` | 64 | project_path | Normale | Non documentée |

### Fichier : `architecture_analyzer.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `analyze_architecture` | 14 | project_path | Normale | Non documentée |
| `generate_architecture_document` | 142 | analysis, output_path | Normale | Non documentée |

### Fichier : `change_detector.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `scan_project` | 12 | project_path | Normale | Non documentée |
| `detect_changes` | 38 | project_path, snapshot_path | Normale | Non documentée |
| `test_documentation_update` | 75 | Aucun | Normale | Non documentée |

### Fichier : `python_analyzer.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `analyze_python_file` | 73 | file_path | Normale | Non documentée |
| `analyze_project` | 99 | project_path | Normale | Non documentée |

### Fichier : `api_documentation_generator.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `generate_api_documentation` | 4 | analysis | Normale | Non documentée |
| `save_api_documentation` | 31 | analysis, output_path | Normale | Non documentée |

### Fichier : `pdf_report_generator.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `get_value` | 25 | data | Normale | Non documentée |
| `safe_text` | 32 | value | Normale | Non documentée |
| `as_list` | 36 | value | Normale | Non documentée |
| `draw_page_number` | 46 | canvas, document | Normale | Non documentée |
| `get_project_root` | 70 | files | Normale | Non documentée |
| `get_project_name` | 97 | analysis, project_root | Normale | Non documentée |
| `build_project_tree` | 119 | files, project_root | Normale | Non documentée |
| `detect_dependencies` | 166 | project_root, files | Normale | Non documentée |
| `detect_test_files` | 228 | files | Normale | Non documentée |
| `save_pdf_report` | 251 | analysis, api_analysis, output_path | Normale | Non documentée |

### Fichier : `pdf_report_generator_backup.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `get_value` | 18 | data | Normale | Non documentée |
| `save_pdf_report` | 25 | analysis, api_analysis, output_path | Normale | Non documentée |

### Fichier : `readme_generator.py`

| Fonction | Ligne | Paramètres | Type | Description |
|---|---:|---|---|---|
| `is_uuid` | 11 | value | Normale | Vérifie si le nom fourni ressemble à un UUID. |
| `get_project_name` | 28 | analysis | Normale | Récupère un nom de projet lisible. |
| `clean_markdown` | 47 | value | Normale | Nettoie les valeurs pour leur affichage dans Markdown. |
| `format_parameters` | 56 | parameters | Normale | Formate les paramètres d'une fonction ou d'une route. |
| `generate_project_tree` | 75 | files | Normale | Construit une arborescence simple à partir des fichiers analysés. |
| `generate_functions_section` | 135 | files | Normale | Génère la documentation des fonctions Python. |
| `generate_classes_section` | 198 | files | Normale | Génère la documentation des classes et de leurs méthodes. |
| `generate_api_section` | 283 | api_analysis | Normale | Génère la documentation des endpoints API détectés. |
| `generate_dependencies_section` | 367 | files | Normale | Récupère les imports Python détectés. |
| `generate_analysis_section` | 431 | analysis | Normale | Non documentée |
| `generate_readme` | 457 | analysis, api_analysis | Normale | Génère un README Markdown complet. |
| `save_readme` | 536 | analysis, output_path, api_analysis | Normale | Génère et enregistre le fichier README.md. |


## Classes détectées

### Fichier : `schemas.py`

#### Classe `AnalyzeRequest`

- **Ligne :** 4
- **Description :** Non documentée

#### Classe `GenerateReadmeRequest`

- **Ligne :** 11
- **Description :** Non documentée

### Fichier : `python_analyzer.py`

#### Classe `ProjectAnalyzer`

- **Ligne :** 14
- **Description :** Non documentée

| Méthode | Ligne | Paramètres | Description |
|---|---:|---|---|
| `__init__` | 15 | self | Non documentée |
| `visit_FunctionDef` | 22 | self, node | Non documentée |
| `visit_AsyncFunctionDef` | 25 | self, node | Non documentée |
| `_analyze_function` | 28 | self, node, is_async | Non documentée |
| `visit_ClassDef` | 50 | self, node | Non documentée |
| `visit_Import` | 65 | self, node | Non documentée |
| `visit_ImportFrom` | 69 | self, node | Non documentée |


## Documentation des API

**Nombre total d'endpoints :** 13

| Méthode HTTP | Chemin | Fonction | Paramètres | Fichier |
|---|---|---|---|---|
| `GET` | `/` | `home` | Aucun | `main.py` |
| `GET` | `/health` | `health` | Aucun | `main.py` |
| `POST` | `/api/analyze` | `analyze` | request | `main.py` |
| `POST` | `/api/analyze-apis` | `analyze_apis` | request | `main.py` |
| `POST` | `/api/generate-readme` | `generate_readme_endpoint` | request | `main.py` |
| `POST` | `/api/generate-api-docs` | `generate_api_docs` | request | `main.py` |
| `POST` | `/api/upload-project` | `upload_project` | file | `main.py` |
| `POST` | `/api/generate-pdf-report` | `generate_pdf_report` | request | `main.py` |
| `GET` | `/api/download-readme` | `download_readme` | Aucun | `main.py` |
| `GET` | `/api/download-report` | `download_report` | Aucun | `main.py` |
| `POST` | `/api/generate-architecture` | `generate_architecture_endpoint` | request | `main.py` |
| `POST` | `/api/detect-changes` | `detect_project_changes` | request | `main.py` |
| `POST` | `/api/auto-update-docs` | `auto_update_documentation` | request | `main.py` |

> Remarque : les routes présentées correspondent aux endpoints détectés automatiquement dans le code.

## Imports et dépendances détectés

- `app.analyzer.api_analyzer`
- `app.analyzer.architecture_analyzer`
- `app.analyzer.change_detector`
- `app.analyzer.python_analyzer`
- `app.generator.api_documentation_generator`
- `app.generator.pdf_report_generator`
- `app.generator.readme_generator`
- `app.schemas`
- `ast`
- `collections`
- `datetime`
- `dotenv`
- `fastapi`
- `fastapi.middleware.cors`
- `fastapi.responses`
- `hashlib`
- `json`
- `openai`
- `os`
- `pathlib`
- `pydantic`
- `re`
- `reportlab.lib`
- `reportlab.lib.enums`
- `reportlab.lib.pagesizes`
- `reportlab.lib.styles`
- `reportlab.lib.units`
- `reportlab.platypus`
- `shutil`
- `stat`
- `uuid`
- `xml.sax.saxutils`
- `zipfile`

### Installation

Créez un environnement virtuel :

```bash
python -m venv .venv
```

Activez l'environnement virtuel :

Windows PowerShell :

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux / macOS :

```bash
source .venv/bin/activate
```

Installez les dépendances si un fichier `requirements.txt` existe :

```bash
pip install -r requirements.txt
```

## Conclusion

Ce README a été généré automatiquement à partir de l'analyse du code source du projet.

La documentation peut être enrichie en ajoutant des docstrings aux fonctions et aux classes.

---

*Documentation générée avec DocuGenius AI.*
