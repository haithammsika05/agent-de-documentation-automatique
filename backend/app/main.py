from app.generator.ai_documentation_generator import generate_ai_documentation

from app.analyzer.architecture_analyzer import (

    analyze_architecture,

    generate_architecture_document,

)

from app.llm.ollama_service import explain_code

from app.llm.schemas import ExplainCodeRequest

from fastapi import HTTPException

import httpx



from app.analyzer.project_ai_analyzer import analyze_project_with_ai

from app.llm.schemas import ProjectAIAnalyzeRequest

from app.analyzer.change_detector import detect_changes

import shutil

import stat

import uuid

import zipfile

from app.analyzer.architecture_analyzer import (

    analyze_architecture,

    generate_architecture_document

)

from app.analyzer.change_detector import detect_changes

from pathlib import Path



from fastapi import FastAPI, File, HTTPException, UploadFile

from fastapi.middleware.cors import CORSMiddleware

from fastapi.responses import FileResponse



from app.analyzer.api_analyzer import analyze_project_apis

from app.analyzer.python_analyzer import analyze_project



from app.generator.api_documentation_generator import (

    save_api_documentation,

)

from app.generator.readme_generator import save_readme

from app.generator.pdf_report_generator import save_pdf_report



from app.schemas import AnalyzeRequest, GenerateReadmeRequest





# =========================================================

# CONFIGURATION

# =========================================================



app = FastAPI(

    title="DocuGenius AI",

    description="Agent intelligent de documentation automatique",

    version="1.0.0",

)



BASE_DIR = Path(__file__).resolve().parents[2]

UPLOAD_DIR = BASE_DIR / "uploads"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)



MAX_UPLOAD_SIZE = 50 * 1024 * 1024

MAX_EXTRACTED_SIZE = 200 * 1024 * 1024

MAX_FILES = 5000





# =========================================================

# CORS

# =========================================================



app.add_middleware(

    CORSMiddleware,

    allow_origins=[

        "http://localhost:5173",

        "http://localhost:5174",

        "http://127.0.0.1:5173",

        "http://127.0.0.1:5174",

    ],

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"],

)





# =========================================================

# UTILITAIRES

# =========================================================



def validate_project_path(project_path: str) -> Path:

    """Vérifie que le chemin du projet existe et correspond à un dossier."""



    project_dir = Path(project_path).expanduser().resolve()



    if not project_dir.exists():

        raise HTTPException(

            status_code=404,

            detail="Le dossier du projet est introuvable.",

        )



    if not project_dir.is_dir():

        raise HTTPException(

            status_code=400,

            detail="Le chemin fourni ne correspond pas à un dossier.",

        )



    return project_dir





def safe_extract_zip(zip_file: Path, destination: Path) -> None:

    """Extrait une archive ZIP en vérifiant les chemins et les limites."""



    total_size = 0

    file_count = 0

    destination = destination.resolve()



    with zipfile.ZipFile(zip_file, "r") as archive:

        for info in archive.infolist():



            file_count += 1



            if file_count > MAX_FILES:

                raise ValueError(

                    "L'archive contient trop de fichiers."

                )



            member_path = Path(info.filename)



            if member_path.is_absolute() or ".." in member_path.parts:

                raise ValueError(

                    "L'archive contient un chemin non autorisé."

                )



            if info.flag_bits & 0x1:

                raise ValueError(

                    "Les archives ZIP protégées par mot de passe ne sont pas acceptées."

                )



            unix_mode = info.external_attr >> 16



            if stat.S_ISLNK(unix_mode):

                raise ValueError(

                    "Les liens symboliques ne sont pas autorisés."

                )



            target = (destination / member_path).resolve()



            if target != destination and destination not in target.parents:

                raise ValueError(

                    "Chemin d'extraction non autorisé."

                )



            if not info.is_dir():

                total_size += info.file_size



            if total_size > MAX_EXTRACTED_SIZE:

                raise ValueError(

                    "La taille extraite dépasse la limite autorisée."

                )



        archive.extractall(destination)





# =========================================================

# ROUTE PRINCIPALE

# =========================================================



@app.get("/")

def home():

    return {

        "message": "Bienvenue sur DocuGenius AI",

        "version": "1.0.0",

    }





@app.get("/health")

def health():

    return {

        "status": "OK",

        "message": "API DocuGenius AI opérationnelle",

    }





# =========================================================

# ANALYSE DU PROJET

# =========================================================



@app.post("/api/analyze")

def analyze(request: AnalyzeRequest):



    try:

        project_dir = validate_project_path(

            request.project_path

        )



        analysis = analyze_project(str(project_dir))



        return {

            "message": "Analyse du projet terminée avec succès",

            "analysis": analysis,

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant l'analyse : {str(error)}",

        )





# =========================================================

# ANALYSE DES API

# =========================================================



@app.post("/api/analyze-apis")

def analyze_apis(request: AnalyzeRequest):



    try:

        project_dir = validate_project_path(

            request.project_path

        )



        api_analysis = analyze_project_apis(

            str(project_dir)

        )



        return {

            "message": "Analyse des API terminée avec succès",

            "api_analysis": api_analysis,

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant l'analyse des API : {str(error)}",

        )





# =========================================================

# GENERATION DU README

# =========================================================



@app.post("/api/generate-readme")

def generate_readme_endpoint(

    request: GenerateReadmeRequest

):



    try:

        project_dir = validate_project_path(

            request.project_path

        )



        analysis = analyze_project(str(project_dir))



        api_analysis = analyze_project_apis(

            str(project_dir)

        )



        output_path = (

            Path(request.output_path)

            .expanduser()

            .resolve()

        )



        # Empêcher d'écraser le dossier source

        # ou de créer le README à l'intérieur du projet analysé.

        if (

            output_path == project_dir

            or project_dir in output_path.parents

        ):

            raise HTTPException(

                status_code=400,

                detail="Le README doit être enregistré en dehors du projet analysé.",

            )



        output_path.parent.mkdir(

            parents=True,

            exist_ok=True,

        )



        readme_path = save_readme(

            analysis,

            str(output_path),

            api_analysis=api_analysis,

        )



        return {

            "message": "README généré avec succès",

            "readme_path": str(readme_path),

            "analysis": {

                "total_files": analysis.get("total_files", 0),

                "successful_files": analysis.get(

                    "successful_files", 0

                ),

                "error_files": analysis.get("error_files", 0),

                "total_functions": analysis.get(

                    "total_functions", 0

                ),

                "total_classes": analysis.get(

                    "total_classes", 0

                ),

            },

            "api_analysis": {

                "total_routes": api_analysis.get(

                    "total_routes", 0

                ),

                "routes": api_analysis.get("routes", []),

            },

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant la génération du README : {str(error)}",

        )





# =========================================================

# GENERATION DE LA DOCUMENTATION API

# =========================================================



@app.post("/api/generate-api-docs")

def generate_api_docs(request: AnalyzeRequest):



    try:

        project_dir = validate_project_path(

            request.project_path

        )



        api_analysis = analyze_project_apis(

            str(project_dir)

        )



        output_path = (

            project_dir.parent / "API_DOCUMENTATION.md"

        )



        documentation_path = save_api_documentation(

            api_analysis,

            str(output_path),

        )



        return {

            "message": "Documentation API générée avec succès",

            "documentation_path": str(documentation_path),

            "total_routes": api_analysis.get(

                "total_routes", 0

            ),

            "routes": api_analysis.get("routes", []),

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant la génération de la documentation API : {str(error)}",

        )





# =========================================================

# IMPORTATION D'UN PROJET ZIP

# =========================================================



@app.post("/api/upload-project")

async def upload_project(

    file: UploadFile = File(...)

):



    if not file.filename:

        raise HTTPException(

            status_code=400,

            detail="Aucun fichier sélectionné.",

        )



    if not file.filename.lower().endswith(".zip"):

        raise HTTPException(

            status_code=400,

            detail="Veuillez importer un fichier ZIP.",

        )



    project_id = str(uuid.uuid4())

    project_dir = UPLOAD_DIR / project_id

    zip_path = UPLOAD_DIR / f"{project_id}.zip"



    project_dir.mkdir(

        parents=True,

        exist_ok=True,

    )



    try:

        # Enregistrement avec limite de taille

        uploaded_size = 0



        with zip_path.open("wb") as destination:

            while True:

                chunk = await file.read(1024 * 1024)



                if not chunk:

                    break



                uploaded_size += len(chunk)



                if uploaded_size > MAX_UPLOAD_SIZE:

                    raise HTTPException(

                        status_code=413,

                        detail="Le fichier ZIP dépasse la limite de 50 Mo.",

                    )



                destination.write(chunk)



        if uploaded_size == 0:

            raise HTTPException(

                status_code=400,

                detail="Le fichier ZIP est vide.",

            )



        # Extraction sécurisée

        safe_extract_zip(

            zip_path,

            project_dir,

        )



        return {

            "message": "Projet importé avec succès",

            "project_path": str(project_dir),

            "original_filename": file.filename,

        }



    except HTTPException:

        shutil.rmtree(project_dir, ignore_errors=True)

        zip_path.unlink(missing_ok=True)

        raise



    except zipfile.BadZipFile:

        shutil.rmtree(project_dir, ignore_errors=True)

        zip_path.unlink(missing_ok=True)



        raise HTTPException(

            status_code=400,

            detail="Le fichier fourni n'est pas une archive ZIP valide.",

        )



    except Exception as error:

        shutil.rmtree(project_dir, ignore_errors=True)

        zip_path.unlink(missing_ok=True)



        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant l'importation : {str(error)}",

        )



    finally:

        await file.close()





# =========================================================

# GENERATION DU RAPPORT PDF

# =========================================================



@app.post("/api/generate-pdf-report")

def generate_pdf_report(request: AnalyzeRequest):



    try:

        project_dir = validate_project_path(

            request.project_path

        )



        analysis = analyze_project(str(project_dir))



        api_analysis = analyze_project_apis(

            str(project_dir)

        )



        report_path = (

            project_dir.parent / "RAPPORT_DOCUGENIUS.pdf"

        )



        # Conserver ici la signature attendue par

        # votre pdf_report_generator.py.

        generated_path = save_pdf_report(

            analysis,

            api_analysis,

            str(report_path),

        )



        return {

            "message": "Rapport PDF généré avec succès",

            "report_path": str(generated_path),

            "total_files": analysis.get("total_files", 0),

            "successful_files": analysis.get(

                "successful_files", 0

            ),

            "error_files": analysis.get("error_files", 0),

            "total_functions": analysis.get(

                "total_functions", 0

            ),

            "total_classes": analysis.get(

                "total_classes", 0

            ),

            "total_routes": api_analysis.get(

                "total_routes", 0

            ),

            "files": analysis.get("files", []),

            "routes": api_analysis.get("routes", []),

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant la génération du PDF : {str(error)}",

        )





# =========================================================

# TELECHARGEMENT DU README

# =========================================================



@app.get("/api/download-readme")

def download_readme():



    readme_path = UPLOAD_DIR / "README_GENERATED.md"



    if not readme_path.exists():

        raise HTTPException(

            status_code=404,

            detail="Aucun README disponible au téléchargement.",

        )



    return FileResponse(

        path=str(readme_path),

        filename="README_GENERATED.md",

        media_type="text/markdown",

    )





# =========================================================

# TELECHARGEMENT DU RAPPORT PDF

# =========================================================





@app.get("/api/download-report")

def download_report():



    report_path = UPLOAD_DIR / "RAPPORT_DOCUGENIUS.pdf"



    if not report_path.exists():

        raise HTTPException(

            status_code=404,

            detail="Aucun rapport PDF disponible."

        )



    return FileResponse(

        path=str(report_path),

        filename="RAPPORT_DOCUGENIUS.pdf",

        media_type="application/pdf"

    )

# =========================================================

# GENERATION DE LA DOCUMENTATION D'ARCHITECTURE

# =========================================================



@app.post("/api/generate-architecture")

def generate_architecture_endpoint(request: AnalyzeRequest):



    try:

        project_dir = validate_project_path(request.project_path)



        architecture = analyze_architecture(str(project_dir))



        output_path = (

            project_dir.parent / "ARCHITECTURE.md"

        )



        document_path = generate_architecture_document(

            architecture,

            str(output_path)

        )



        return {

            "message": "Documentation d'architecture générée avec succès",

            "documentation_path": document_path,

            "total_python_files": architecture["total_python_files"],

            "total_modules": architecture["total_modules"],

            "total_components": architecture["total_components"],

            "total_dependencies": len(

                architecture["dependency_graph"]

            ),

            "components": architecture["components"],

            "dependency_graph": architecture["dependency_graph"]

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant la génération de l'architecture : {str(error)}"

        )

@app.post("/api/detect-changes")

def detect_project_changes(request: AnalyzeRequest):

    try:

        project_dir = validate_project_path(request.project_path)



        snapshot_path = (

            project_dir.parent /

            f".{project_dir.name}_snapshot.json"

        )



        changes = detect_changes(

            str(project_dir),

            str(snapshot_path)

        )



        return {

            "message": "Détection des changements terminée",

            "project_name": project_dir.name,

            **changes

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur de détection : {str(error)}"

        )



@app.post("/api/auto-update-docs")

def auto_update_documentation(request: AnalyzeRequest):

    try:

        project_dir = validate_project_path(request.project_path)



        # 1. Détecter les changements

        snapshot_path = (

            project_dir.parent / f".{project_dir.name}_snapshot.json"

        )



        changes = detect_changes(

            str(project_dir),

            str(snapshot_path)

        )



        # Aucun changement : ne pas régénérer inutilement

        if changes["total_changes"] == 0:

            return {

                "message": "Documentation déjà à jour",

                "updated": False,

                "changes": changes,

                "generated_files": []

            }



        # 2. Analyser le code et les API

        analysis = analyze_project(str(project_dir))

        api_analysis = analyze_project_apis(str(project_dir))



        # Les documents sont enregistrés hors du projet source

        output_dir = project_dir.parent

        output_dir.mkdir(parents=True, exist_ok=True)



        generated_files = []



        # 3. Régénérer le README

        readme_path = save_readme(

            analysis,

            str(output_dir / "README_GENERATED.md"),

            api_analysis=api_analysis

        )

        generated_files.append(str(readme_path))



        # 4. Régénérer la documentation API

        api_docs_path = save_api_documentation(

            api_analysis,

            str(output_dir / "API_DOCUMENTATION.md")

        )

        generated_files.append(str(api_docs_path))



        # 5. Régénérer la documentation d'architecture

        architecture = analyze_architecture(str(project_dir))



        architecture_path = generate_architecture_document(

            architecture,

            str(output_dir / "ARCHITECTURE.md")

        )

        generated_files.append(str(architecture_path))



        # 6. Régénérer le rapport PDF

        pdf_path = save_pdf_report(

            analysis,

            api_analysis,

            str(output_dir / "RAPPORT_DOCUGENIUS.pdf")

        )

        generated_files.append(str(pdf_path))



        return {

            "message": "Documentation mise à jour avec succès",

            "updated": True,

            "project_name": project_dir.name,

            "changes": changes,

            "generated_files": generated_files

        }



    except HTTPException:

        raise



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant la mise à jour : {str(error)}"

        )



@app.post("/api/ai/explain-code")

async def explain_code_endpoint(request: ExplainCodeRequest):

    try:

        explanation = await explain_code(

            request.code,

            request.language

        )



        return {

            "success": True,

            "model": "qwen2.5:3b",

            "language": request.language,

            "explanation": explanation

        }



    except httpx.ConnectError:

        raise HTTPException(

            status_code=503,

            detail="Ollama ne répond pas. Vérifiez que le serveur est démarré."

        )



    except httpx.HTTPStatusError as error:

        raise HTTPException(

            status_code=502,

            detail=f"Erreur Ollama : {error.response.status_code}"

        )



    except httpx.RequestError:

        raise HTTPException(

            status_code=503,

            detail="Impossible de communiquer avec Ollama."

        )

# =========================================================

# ANALYSE INTELLIGENTE DU PROJET AVEC OLLAMA

# =========================================================



@app.post("/api/ai/analyze-project")

async def analyze_project_with_ai_endpoint(

    request: ProjectAIAnalyzeRequest

):

    try:

        project_dir = validate_project_path(request.project_path)



        result = await analyze_project_with_ai(

            project_path=str(project_dir),

            max_items=request.max_items

        )



        return {

            "success": True,

            "message": "Analyse intelligente du projet terminée",

            "model": "qwen2.5:3b",

            "result": result

        }



    except HTTPException:

        raise



    except ValueError as error:

        raise HTTPException(

            status_code=400,

            detail=str(error)

        )



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur pendant l'analyse IA : {str(error)}"

        )



# =========================================================

# GENERATION DE LA DOCUMENTATION COMPLETE AVEC OLLAMA

# =========================================================



@app.post("/api/ai/generate-documentation")

async def generate_ai_documentation_endpoint(

    request: ProjectAIAnalyzeRequest

):

    try:

        project_dir = validate_project_path(request.project_path)



        result = await analyze_project_with_ai(

            project_path=str(project_dir),

            max_items=request.max_items

        )



        output_path = (

            project_dir.parent / "AI_DOCUMENTATION.md"

        )



        document_path = generate_ai_documentation(

            result,

            str(output_path)

        )



        return {

            "success": True,

            "message": "Documentation IA générée avec succès",

            "documentation_path": document_path,

            "result": result

        }



    except HTTPException:

        raise



    except ValueError as error:

        raise HTTPException(status_code=400, detail=str(error))



    except Exception as error:

        raise HTTPException(

            status_code=500,

            detail=f"Erreur de génération : {str(error)}"

        )



# =========================================================
# TELECHARGEMENT DE LA DOCUMENTATION IA
# =========================================================

@app.get("/api/ai/download-documentation")
def download_ai_documentation():
    documentation_path = BASE_DIR / "AI_DOCUMENTATION.md"

    if not documentation_path.exists():
        raise HTTPException(
            status_code=404,
            detail="Aucune documentation IA disponible."
        )

    return FileResponse(
        path=str(documentation_path),
        filename="AI_DOCUMENTATION.md",
        media_type="text/markdown"
    )
