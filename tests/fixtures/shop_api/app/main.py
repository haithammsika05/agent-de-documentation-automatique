"""Application entry point: builds the FastAPI app and mounts the routers."""

from fastapi import FastAPI

from app.routes import orders, products

app = FastAPI(title="Shop API")
app.include_router(products.router)
app.include_router(orders.router)


@app.get("/health")
def health() -> dict:
    """Liveness probe."""
    return {"status": "ok"}
