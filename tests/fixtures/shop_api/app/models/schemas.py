"""Pydantic schemas exchanged by the API."""

from pydantic import BaseModel, Field


class ProductIn(BaseModel):
    """Payload used to create a product."""

    name: str
    price: float = Field(gt=0)
    stock: int = 0


class Product(ProductIn):
    id: int


class OrderIn(BaseModel):
    product_id: int
    quantity: int
