"""Tests vérifiant la conformité de la Data Card (Étape 4)."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_CARD_PATH = PROJECT_ROOT / "dataset" / "data_card.md"


def test_data_card_exists_and_has_required_sections() -> None:
    """Vérifie la présence de la Data Card et de toutes les rubriques obligatoires."""
    assert DATA_CARD_PATH.is_file(), "dataset/data_card.md manquant"
    content = DATA_CARD_PATH.read_text(encoding="utf-8")

    required_keywords = [
        "Sources",
        "Licences",
        "Nombre d'exemples",
        "Répartition des langages",
        "Méthodes de nettoyage",
        "Limites",
        "Biais éventuels",
        "182",
        "15",
        "40",
        "80",
        "52",
        "is_synthetic",
    ]
    for kw in required_keywords:
        assert kw in content, f"Section ou chiffre manquant dans data_card.md : {kw}"
