# Documentation API

Projet : backend

Nombre de fichiers Python : 14
Nombre de routes détectées : 13

## Endpoints

### GET /

- **Fonction :** `home`
- **Fichier :** `app\main.py`
- **Ligne :** 154
- **Paramètres :** Aucun

### GET /health

- **Fonction :** `health`
- **Fichier :** `app\main.py`
- **Ligne :** 162
- **Paramètres :** Aucun

### POST /api/analyze

- **Fonction :** `analyze`
- **Fichier :** `app\main.py`
- **Ligne :** 174
- **Paramètres :** request

### POST /api/analyze-apis

- **Fonction :** `analyze_apis`
- **Fichier :** `app\main.py`
- **Ligne :** 203
- **Paramètres :** request

### POST /api/generate-readme

- **Fonction :** `generate_readme_endpoint`
- **Fichier :** `app\main.py`
- **Ligne :** 234
- **Paramètres :** request

### POST /api/generate-api-docs

- **Fonction :** `generate_api_docs`
- **Fichier :** `app\main.py`
- **Ligne :** 316
- **Paramètres :** request

### POST /api/upload-project

- **Fonction :** `upload_project`
- **Fichier :** `app\main.py`
- **Ligne :** 360
- **Paramètres :** file

### POST /api/generate-pdf-report

- **Fonction :** `generate_pdf_report`
- **Fichier :** `app\main.py`
- **Ligne :** 456
- **Paramètres :** request

### GET /api/download-readme

- **Fonction :** `download_readme`
- **Fichier :** `app\main.py`
- **Ligne :** 517
- **Paramètres :** Aucun

### GET /api/download-report

- **Fonction :** `download_report`
- **Fichier :** `app\main.py`
- **Ligne :** 540
- **Paramètres :** Aucun

### POST /api/generate-architecture

- **Fonction :** `generate_architecture_endpoint`
- **Fichier :** `app\main.py`
- **Ligne :** 560
- **Paramètres :** request

### POST /api/detect-changes

- **Fonction :** `detect_project_changes`
- **Fichier :** `app\main.py`
- **Ligne :** 598
- **Paramètres :** request

### POST /api/auto-update-docs

- **Fonction :** `auto_update_documentation`
- **Fichier :** `app\main.py`
- **Ligne :** 628
- **Paramètres :** request
