"""Order endpoints."""

from fastapi import APIRouter, HTTPException

from app.models.schemas import OrderIn
from app.repositories.memory import InMemoryRepository
from app.services.pricing import compute_total, reserve_stock
from app.routes.products import repo as product_repo

router = APIRouter(prefix="/orders", tags=["orders"])
orders = InMemoryRepository()


@router.post("", status_code=201)
def create_order(order: OrderIn) -> dict:
    """Create an order after reserving stock."""
    product = product_repo.get(order.product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Unknown product")
    if not reserve_stock(product_repo, order.product_id, order.quantity):
        raise HTTPException(status_code=409, detail="Insufficient stock")
    total = compute_total(product["price"], order.quantity)
    return orders.add({"product_id": order.product_id, "quantity": order.quantity, "total": total})
