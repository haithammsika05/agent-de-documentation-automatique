# Architecture du projet backend

## 1. Présentation générale

Le projet **backend** contient 14 fichiers Python, 14 modules et 5 composants.

Cette documentation est générée automatiquement à partir de l'analyse statique du code source.

## 2. Organisation des composants

### Racine du projet
- `check_openai_connection`

### app
- `app.main`
- `app.schemas`

### app\analyzer
- `app.analyzer`
- `app.analyzer.api_analyzer`
- `app.analyzer.architecture_analyzer`
- `app.analyzer.change_detector`
- `app.analyzer.python_analyzer`

### app\generator
- `app.generator`
- `app.generator.api_documentation_generator`
- `app.generator.pdf_report_generator`
- `app.generator.pdf_report_generator_backup`
- `app.generator.readme_generator`

### tests
- `tests.test_analyzer`

## 3. Description des modules

### `check_openai_connection`

- **Fichier :** `check_openai_connection.py`
- **Classes :** 0
- **Fonctions :** 0
- **Dépendances internes :** 0

### `app.main`

- **Fichier :** `app\main.py`
- **Classes :** 0
- **Fonctions :** 15
- **Dépendances internes :** 10

**Fonctions :**
- `analyze()`
- `analyze_apis()`
- `auto_update_documentation()`
- `detect_project_changes()`
- `download_readme()`
- `download_report()`
- `generate_api_docs()`
- `generate_architecture_endpoint()`
- `generate_pdf_report()`
- `generate_readme_endpoint()`
- `health()`
- `home()`
- `safe_extract_zip()`
- `upload_project()`
- `validate_project_path()`

**Dépendances internes :**
- `app.analyzer`
- `app.analyzer.api_analyzer`
- `app.analyzer.architecture_analyzer`
- `app.analyzer.change_detector`
- `app.analyzer.python_analyzer`
- `app.generator`
- `app.generator.api_documentation_generator`
- `app.generator.pdf_report_generator`
- `app.generator.readme_generator`
- `app.schemas`

### `app.schemas`

- **Fichier :** `app\schemas.py`
- **Classes :** 2
- **Fonctions :** 0
- **Dépendances internes :** 0

**Classes :**
- `AnalyzeRequest`
- `GenerateReadmeRequest`

### `tests.test_analyzer`

- **Fichier :** `tests\test_analyzer.py`
- **Classes :** 0
- **Fonctions :** 4
- **Dépendances internes :** 4

**Fonctions :**
- `test_api_analyzer_detects_fastapi_route()`
- `test_architecture_analyzer_detects_module()`
- `test_architecture_document_is_generated()`
- `test_python_analyzer_detects_project()`

**Dépendances internes :**
- `app.analyzer`
- `app.analyzer.api_analyzer`
- `app.analyzer.architecture_analyzer`
- `app.analyzer.python_analyzer`

### `app.analyzer.api_analyzer`

- **Fichier :** `app\analyzer\api_analyzer.py`
- **Classes :** 0
- **Fonctions :** 2
- **Dépendances internes :** 0

**Fonctions :**
- `analyze_api_file()`
- `analyze_project_apis()`

### `app.analyzer.architecture_analyzer`

- **Fichier :** `app\analyzer\architecture_analyzer.py`
- **Classes :** 0
- **Fonctions :** 2
- **Dépendances internes :** 0

**Fonctions :**
- `analyze_architecture()`
- `generate_architecture_document()`

### `app.analyzer.change_detector`

- **Fichier :** `app\analyzer\change_detector.py`
- **Classes :** 0
- **Fonctions :** 3
- **Dépendances internes :** 0

**Fonctions :**
- `detect_changes()`
- `scan_project()`
- `test_documentation_update()`

### `app.analyzer.python_analyzer`

- **Fichier :** `app\analyzer\python_analyzer.py`
- **Classes :** 1
- **Fonctions :** 9
- **Dépendances internes :** 0

**Classes :**
- `ProjectAnalyzer`

**Fonctions :**
- `__init__()`
- `_analyze_function()`
- `analyze_project()`
- `analyze_python_file()`
- `visit_AsyncFunctionDef()`
- `visit_ClassDef()`
- `visit_FunctionDef()`
- `visit_Import()`
- `visit_ImportFrom()`

### `app.analyzer`

- **Fichier :** `app\analyzer\__init__.py`
- **Classes :** 0
- **Fonctions :** 0
- **Dépendances internes :** 0

### `app.generator.api_documentation_generator`

- **Fichier :** `app\generator\api_documentation_generator.py`
- **Classes :** 0
- **Fonctions :** 2
- **Dépendances internes :** 0

**Fonctions :**
- `generate_api_documentation()`
- `save_api_documentation()`

### `app.generator.pdf_report_generator`

- **Fichier :** `app\generator\pdf_report_generator.py`
- **Classes :** 0
- **Fonctions :** 10
- **Dépendances internes :** 0

**Fonctions :**
- `as_list()`
- `build_project_tree()`
- `detect_dependencies()`
- `detect_test_files()`
- `draw_page_number()`
- `get_project_name()`
- `get_project_root()`
- `get_value()`
- `safe_text()`
- `save_pdf_report()`

### `app.generator.pdf_report_generator_backup`

- **Fichier :** `app\generator\pdf_report_generator_backup.py`
- **Classes :** 0
- **Fonctions :** 2
- **Dépendances internes :** 0

**Fonctions :**
- `get_value()`
- `save_pdf_report()`

### `app.generator.readme_generator`

- **Fichier :** `app\generator\readme_generator.py`
- **Classes :** 0
- **Fonctions :** 12
- **Dépendances internes :** 0

**Fonctions :**
- `clean_markdown()`
- `format_parameters()`
- `generate_analysis_section()`
- `generate_api_section()`
- `generate_classes_section()`
- `generate_dependencies_section()`
- `generate_functions_section()`
- `generate_project_tree()`
- `generate_readme()`
- `get_project_name()`
- `is_uuid()`
- `save_readme()`

### `app.generator`

- **Fichier :** `app\generator\__init__.py`
- **Classes :** 0
- **Fonctions :** 0
- **Dépendances internes :** 0

## 4. Relations entre les modules

- `app.main` dépend de `app.analyzer`.
- `app.main` dépend de `app.analyzer.api_analyzer`.
- `app.main` dépend de `app.analyzer.architecture_analyzer`.
- `app.main` dépend de `app.analyzer.change_detector`.
- `app.main` dépend de `app.analyzer.python_analyzer`.
- `app.main` dépend de `app.generator`.
- `app.main` dépend de `app.generator.api_documentation_generator`.
- `app.main` dépend de `app.generator.pdf_report_generator`.
- `app.main` dépend de `app.generator.readme_generator`.
- `app.main` dépend de `app.schemas`.
- `tests.test_analyzer` dépend de `app.analyzer`.
- `tests.test_analyzer` dépend de `app.analyzer.api_analyzer`.
- `tests.test_analyzer` dépend de `app.analyzer.architecture_analyzer`.
- `tests.test_analyzer` dépend de `app.analyzer.python_analyzer`.

## 5. Schéma des dépendances

```mermaid
graph TD
    app_main["app.main"] --> app_analyzer["app.analyzer"]
    app_main["app.main"] --> app_analyzer_api_analyzer["app.analyzer.api_analyzer"]
    app_main["app.main"] --> app_analyzer_architecture_analyzer["app.analyzer.architecture_analyzer"]
    app_main["app.main"] --> app_analyzer_change_detector["app.analyzer.change_detector"]
    app_main["app.main"] --> app_analyzer_python_analyzer["app.analyzer.python_analyzer"]
    app_main["app.main"] --> app_generator["app.generator"]
    app_main["app.main"] --> app_generator_api_documentation_generator["app.generator.api_documentation_generator"]
    app_main["app.main"] --> app_generator_pdf_report_generator["app.generator.pdf_report_generator"]
    app_main["app.main"] --> app_generator_readme_generator["app.generator.readme_generator"]
    app_main["app.main"] --> app_schemas["app.schemas"]
    tests_test_analyzer["tests.test_analyzer"] --> app_analyzer["app.analyzer"]
    tests_test_analyzer["tests.test_analyzer"] --> app_analyzer_api_analyzer["app.analyzer.api_analyzer"]
    tests_test_analyzer["tests.test_analyzer"] --> app_analyzer_architecture_analyzer["app.analyzer.architecture_analyzer"]
    tests_test_analyzer["tests.test_analyzer"] --> app_analyzer_python_analyzer["app.analyzer.python_analyzer"]
```

## 6. Limites de l'analyse

- Analyse statique des fichiers Python uniquement.
- Les imports dynamiques ne sont pas détectés.
- Les dépendances externes ne sont pas représentées dans le graphe interne.
- Les relations détectées ne prouvent pas un flux d'exécution réel.
