"""Service de gestion des utilisateurs."""

from typing import Optional


class BaseService:
    """Classe de base pour les services métier."""

    def health(self) -> str:
        """Retourne l'état du service."""
        return "ok"


class UserService(BaseService):
    """Gère les opérations CRUD sur les utilisateurs."""

    def __init__(self) -> None:
        self.users: list[dict] = []

    def get_all(self, limit: int = 10) -> list[dict]:
        """Retourne au plus `limit` utilisateurs."""
        return self.users[:limit]

    def get_by_id(self, user_id: int) -> Optional[dict]:
        """Recherche un utilisateur par son identifiant."""
        for user in self.users:
            if user.get("id") == user_id:
                return user
        return None

    def create(self, username: str, email: str) -> dict:
        """Ajoute un nouvel utilisateur en mémoire."""
        user = {"id": len(self.users) + 1, "username": username, "email": email}
        self.users.append(user)
        return user
