"""Product endpoints."""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.models.schemas import Product, ProductIn
from app.repositories.memory import InMemoryRepository

router = APIRouter(prefix="/products", tags=["products"])
repo = InMemoryRepository()


@router.get("", response_model=list[Product])
def list_products(limit: int = Query(20, le=100), search: Optional[str] = None):
    """List products, optionally filtered by a search term."""
    items = repo.list(limit=limit)
    if search:
        items = [p for p in items if search.lower() in p["name"].lower()]
    return items


@router.post("", response_model=Product, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductIn):
    """Create a product."""
    return repo.add(payload.model_dump())


@router.get("/{product_id}", response_model=Product)
def get_product(product_id: int):
    item = repo.get(product_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return item


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: int) -> None:
    """Delete a product."""
    if not repo.delete(product_id):
        raise HTTPException(status_code=404, detail="Product not found")
