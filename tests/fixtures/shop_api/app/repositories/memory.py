"""In-memory storage used instead of a real database."""

from typing import Optional


class InMemoryRepository:
    """Stores dictionaries indexed by an auto-incremented integer id."""

    def __init__(self) -> None:
        self._items: dict[int, dict] = {}
        self._next_id = 1

    def add(self, data: dict) -> dict:
        """Insert ``data`` and return the stored record (with its new ``id``)."""
        record = {**data, "id": self._next_id}
        self._items[self._next_id] = record
        self._next_id += 1
        return record

    def get(self, item_id: int) -> Optional[dict]:
        return self._items.get(item_id)

    def list(self, limit: int = 50, offset: int = 0) -> list[dict]:
        """Return a page of records.

        Args:
            limit: Maximum number of records.
            page: Page number to return.
        """
        values = list(self._items.values())
        return values[offset : offset + limit]

    def delete(self, item_id: int) -> bool:
        return self._items.pop(item_id, None) is not None
