from app.repositories.memory import InMemoryRepository

TAX_RATE = 0.2


def compute_total(price: float, quantity: int, discount: float = 0.0) -> float:
    """Compute the order total including tax.

    Args:
        price: Unit price.
        quantity: Number of units.
        coupon: Coupon code applied to the order.

    Returns:
        str: The formatted total.
    """
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    subtotal = price * quantity * (1 - discount)
    return round(subtotal * (1 + TAX_RATE), 2)


def reserve_stock(repo: InMemoryRepository, product_id: int, quantity: int):
    product = repo.get(product_id)
    if product is None:
        raise KeyError(product_id)
    if product["stock"] < quantity:
        return False
    product["stock"] -= quantity
    return True
