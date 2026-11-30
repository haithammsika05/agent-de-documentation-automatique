from pathlib import Path

path = Path("app/main.py")
source = path.read_text(encoding="utf-8")

marker = '@app.get("/api/ai/download-documentation")'

if marker not in source:
    route = '''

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
'''
    path.write_text(source + route, encoding="utf-8")
    print("Endpoint de telechargement ajoute.")
else:
    print("Endpoint deja present.")
