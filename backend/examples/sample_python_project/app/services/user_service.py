"""Service de gestion des utilisateurs pour le projet de démonstration."""

from typing import Optional


class UserService:
    """Gère les opérations métier sur les utilisateurs."""

    def __init__(self, db_name: str = "memory") -> None:
        self.db_name = db_name
        self._users: dict[int, dict] = {}

    def get_user(self, user_id: int) -> Optional[dict]:
        """Retourne un utilisateur par son identifiant, ou None s'il est absent."""
        return self._users.get(user_id)

    def create_user(self, user_id: int, name: str, email: str) -> dict:
        """Crée et enregistre un nouvel utilisateur."""
        user = {"id": user_id, "name": name, "email": email}
        self._users[user_id] = user
        return user


def format_username(name: str) -> str:
    """Normalise le nom d'utilisateur en minuscules sans espaces superflus."""
    return name.strip().lower()
