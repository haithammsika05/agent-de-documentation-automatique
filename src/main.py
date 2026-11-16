"""Point d'entrée minimal du squelette exécutable (Semaine 1 - S1-4)."""

from typing import Dict
from src import __version__


def get_project_status() -> Dict[str, str]:
    """Retourne l'état initial du service pour vérifier le squelette exécutable."""
    return {
        "project": "Agent de documentation automatique",
        "status": "ok",
        "version": __version__,
        "model": "qwen2.5-coder:7b",
    }


def main() -> int:
    """Exécute la vérification de démarrage du squelette."""
    info = get_project_status()
    print(f"[{info['project']}] v{info['version']} - statut : {info['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
