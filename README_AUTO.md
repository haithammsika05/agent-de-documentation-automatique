# 9988bf80-23d7-489e-a285-0673cd25f8c2

## Présentation du projet

Ce projet contient 6 fichiers Python.

## Statistiques

- Fichiers analysés : 6
- Fichiers réussis : 6
- Fichiers en erreur : 0
- Fonctions détectées : 11
- Classes détectées : 1

## Structure et composants

### main.py

- Nombre de lignes : 28

**Imports :**

- `app.models`
- `app.services`
- `fastapi`

**Fonctions :**

- `home()` (ligne 8)
  - Retourne le statut de l'application.
- `list_books()` (ligne 13)
  - Retourne la liste des livres.
- `create_book(book)` (ligne 18)
  - Ajoute un livre à la bibliothèque.
- `book_details(book_id)` (ligne 23)
  - Retourne un livre par son identifiant.

### models.py

- Nombre de lignes : 7

**Imports :**

- `pydantic`

**Classes :**

- **Book**
  - Représente un livre de la bibliothèque.

### services.py

- Nombre de lignes : 20

**Imports :**

- `app.models`

**Fonctions :**

- `get_books()` (ligne 8)
  - Récupère tous les livres.
- `add_book(book)` (ligne 12)
  - Ajoute un livre et retourne son identifiant.
- `count_books()` (ligne 18)
  - Compte les livres enregistrés.

### utils.py

- Nombre de lignes : 7

**Fonctions :**

- `normalize_title(title)` (ligne 1)
  - Nettoie un titre en supprimant les espaces inutiles.
- `is_recent(year)` (ligne 5)
  - Indique si le livre est paru depuis 2000.

### __init__.py

- Nombre de lignes : 0

### test_utils.py

- Nombre de lignes : 8

**Imports :**

- `app.utils`

**Fonctions :**

- `test_normalize_title()` (ligne 3)
- `test_is_recent()` (ligne 6)

## Résultat de l'analyse

Documentation générée automatiquement par DocuGenius AI.
