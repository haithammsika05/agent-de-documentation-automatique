"""Point d'entrée de l'application FastAPI AutoDoc AI."""

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.core.config import get_settings

# Charge les variables d'environnement depuis le fichier .env (s'il existe)
load_dotenv()
settings = get_settings()

APP_NAME = settings.app_name
APP_VERSION = settings.app_version
ALLOWED_ORIGINS = settings.allowed_origins.split(",")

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
