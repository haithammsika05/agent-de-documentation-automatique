"""Point d'entrée de l'application FastAPI AutoDoc AI."""

import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router

# Charge les variables d'environnement depuis le fichier .env (s'il existe)
load_dotenv()

APP_NAME = os.getenv("APP_NAME", "AutoDoc AI")
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")
ALLOWED_ORIGINS = os.getenv(
    "ALLOWED_ORIGINS", "http://localhost:8501,http://127.0.0.1:8501"
).split(",")

app = FastAPI(
    title=APP_NAME,
    description=(
        "Backend et agent IA pour la documentation automatique de projets logiciels. "
        "Conçu pour être consommé par l'interface Streamlit."
    ),
    version=APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

# Autoriser les requêtes provenant du frontend Streamlit
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in ALLOWED_ORIGINS if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Enregistrement des routes de l'API
app.include_router(api_router)
