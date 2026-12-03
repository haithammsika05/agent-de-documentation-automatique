# Contrat d'intégration API — AutoDoc AI (Backend ↔ Streamlit)

**Base URL :** `http://localhost:8000` (variable côté Streamlit : `BACKEND_URL=http://localhost:8000`)  
**Swagger UI :** `http://localhost:8000/docs`

---

## 1. Santé du serveur
- **Méthode & URL :** `GET /health`
- **Réponse `200 OK` :**
```json
{
  "status": "ok",
  "app": "AutoDoc AI",
  "version": "0.1.0",
  "environment": "development"
}
```

## 2. Importation d'un projet
- **Méthode & URL :** `POST /api/projects/import`
- **Paramètres :**
  - `file` (`multipart/form-data`, archive `.zip` ≤ 50 Mo, protégée contre Zip Slip), **ou**
  - `local_path` (chemin local accessible par le backend), **ou**
  - `github_url` (URL `https://github.com/...`).
- **Réponse `200 OK` :**
```json
{
  "project_id": "a1b2c3d4",
  "project_name": "sample_python_project",
  "source_type": "local",
  "status": "imported"
}
```
- **Erreurs :** `400 Bad Request` (fichier non ZIP, Zip Slip, URL invalide), `404 Not Found` (dossier local introuvable).

## 3. Lancement de l'analyse
- **Méthode & URL :** `POST /api/projects/analyze`
- **Corps JSON :** `{ "project_id": "a1b2c3d4" }`
- **Réponse `200 OK` :**
```json
{
  "project_id": "a1b2c3d4",
  "project_name": "sample_python_project",
  "status": "completed",
  "processing_time_sec": 0.042,
  "statistics": {
    "files_analyzed": 3,
    "functions": 3,
    "classes": 2,
    "endpoints": 2
  },
  "documentation": {
    "readme": "README.md",
    "modules": "modules.md",
    "openapi": "openapi.yaml",
    "architecture": "architecture.md"
  },
  "discrepancies": []
}
```

## 4. Informations du projet
- **Méthode & URL :** `GET /api/projects/{project_id}`
- **Erreurs :** `404 Not Found` si `project_id` inconnu.

## 5. Documentation générée
- **Méthode & URL :** `GET /api/projects/{project_id}/documentation`
- **Réponse `200 OK` :** retourne les noms de fichiers et le contenu texte (`readme`, `modules`, `openapi_yaml`, `openapi_json`, `architecture`).

## 6. Écarts code / documentation
- **Méthode & URL :** `GET /api/projects/{project_id}/discrepancies`
- **Réponse `200 OK` :** liste des écarts (`coherent`, `obsolete`, `missing`, `incorrect`) avec `file`, `element`, `code_evidence` et `line`.

## 7. Questions sur le projet (RAG)
- **Méthode & URL :** `POST /api/projects/{project_id}/ask`
- **Corps JSON :** `{ "question": "Où se trouve UserService ?" }`
- **Réponse `200 OK` :** `{ "answer": "...", "sources": [{"file_path": "...", "start_line": 1, "end_line": 25, "excerpt": "..."}] }`
