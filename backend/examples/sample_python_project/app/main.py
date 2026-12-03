"""API FastAPI de démonstration."""

from fastapi import FastAPI
from pydantic import BaseModel

from app.services.user_service import UserService

app = FastAPI(title="Sample Users API", version="1.0.0")
service = UserService()


class CreateUserRequest(BaseModel):
    """Schéma de création d'utilisateur."""

    id: int
    name: str
    email: str


@app.get("/users/{user_id}")
def read_user(user_id: int) -> dict:
    """Récupère un utilisateur par son ID."""
    user = service.get_user(user_id)
    return {"user": user}


@app.post("/users")
def create_user(payload: CreateUserRequest) -> dict:
    """Crée un nouvel utilisateur."""
    return service.create_user(payload.id, payload.name, payload.email)
