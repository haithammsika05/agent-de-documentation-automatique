from pathlib import Path

main_file = Path("app/main.py")
source = main_file.read_text(encoding="utf-8")

imports = [
    "from app.analyzer.project_ai_analyzer import analyze_project_with_ai",
    "from app.generator.ai_documentation_generator import generate_ai_documentation",
    "from app.llm.schemas import ProjectAIAnalyzeRequest",
]

for line in imports:
    if line not in source:
        source = line + "\n" + source

marker = '@app.post("/api/ai/generate-documentation")'

if marker not in source:
    endpoint = '''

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
'''
    source += endpoint

main_file.write_text(source, encoding="utf-8")
print("Endpoint de documentation IA ajouté.")
