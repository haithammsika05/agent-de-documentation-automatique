# backend

## Présentation du projet

Ce projet contient 6 fichiers Python.

## Statistiques

- Fichiers analysés : 6
- Fichiers réussis : 6
- Fichiers en erreur : 0
- Fonctions détectées : 8
- Classes détectées : 3

## Structure et composants

### main.py

- Nombre de lignes : 80

**Imports :**

- `app.analyzer.python_analyzer`
- `app.generator.readme_generator`
- `app.schemas`
- `fastapi`
- `pathlib`

**Fonctions :**

- `accueil()` (ligne 18)
- `health()` (ligne 26)
- `analyze(request)` (ligne 31)
- `generate_readme_endpoint(request)` (ligne 47)

### schemas.py

- Nombre de lignes : 17

**Imports :**

- `pydantic`

**Classes :**

- **AnalyzeRequest**
- **GenerateReadmeRequest**

### python_analyzer.py

- Nombre de lignes : 148

**Imports :**

- `ast`
- `pathlib`

**Fonctions :**

- `analyze_python_file(file_path)` (ligne 73)
- `analyze_project(project_path)` (ligne 99)

**Classes :**

- **ProjectAnalyzer**
  - Méthode : `__init__`
  - Méthode : `visit_FunctionDef`
  - Méthode : `visit_AsyncFunctionDef`
  - Méthode : `_analyze_function`
  - Méthode : `visit_ClassDef`
  - Méthode : `visit_Import`
  - Méthode : `visit_ImportFrom`

### __init__.py

- Nombre de lignes : 0

### readme_generator.py

- Nombre de lignes : 117

**Imports :**

- `pathlib`

**Fonctions :**

- `generate_readme(analysis)` (ligne 5)
- `save_readme(analysis, output_path)` (ligne 103)

### __init__.py

- Nombre de lignes : 0

## Résultat de l'analyse

Documentation générée automatiquement par DocuGenius AI.
