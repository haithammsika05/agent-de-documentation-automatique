# Shop API

Small FastAPI service to manage products and orders.

## Endpoints

- `GET /products` — list products
- `POST /products` — create a product
- `GET /products/{product_id}` — fetch one product
- `DELETE /legacy/cleanup` — purge old data

Run with `uvicorn app.main:app`.
