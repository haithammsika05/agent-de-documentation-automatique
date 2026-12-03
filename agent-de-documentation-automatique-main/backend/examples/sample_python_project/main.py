"""Application FastAPI de démonstration pour les tests d'AutoDoc AI."""

from fastapi import FastAPI
from services.user_service import UserService

app = FastAPI(title="Sample Project API", version="1.0.0")
user_service = UserService()


@app.get("/users")
def list_users(limit: int = 10) -> list[dict]:
    """Retourne la liste des utilisateurs."""
    return user_service.get_all(limit=limit)


@app.post("/users")
def create_user(username: str, email: str) -> dict:
    """Crée un nouvel utilisateur."""
    return user_service.create(username=username, email=email)
