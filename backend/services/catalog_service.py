"""Catalog search, filtering, sorting, and product lookup services."""

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException, status

from backend.db import get_connection
from backend.models import CatalogResponse, ProductOut

SORT_CLAUSES = {
    "id_asc": "id ASC",
    "price_asc": "price ASC, id ASC",
    "price_desc": "price DESC, id ASC",
    "name_asc": "name ASC, id ASC",
}


def list_products(
    q: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    in_stock_only: bool = False,
    sort: str = "id_asc",
) -> CatalogResponse:
    """Search and filter the product catalog with safe parameterized SQL."""
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=422,
            detail="min_price cannot be greater than max_price",
        )

    order_by = SORT_CLAUSES.get(sort)
    if order_by is None:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported sort option '{sort}'. Allowed: {', '.join(SORT_CLAUSES)}",
        )

    clauses: list[str] = []
    params: list[object] = []

    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        clauses.append("(LOWER(name) LIKE ? OR LOWER(description) LIKE ? OR LOWER(sku) LIKE ?)")
        params.extend([term, term, term])

    if category and category.strip() and category.strip().lower() != "all":
        clauses.append("LOWER(category) = ?")
        params.append(category.strip().lower())

    if min_price is not None:
        clauses.append("price >= ?")
        params.append(float(min_price))

    if max_price is not None:
        clauses.append("price <= ?")
        params.append(float(max_price))

    if in_stock_only:
        clauses.append("stock > 0")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query_sql = f"""
        SELECT id, sku, name, category, description, price, stock, image_emoji
        FROM products
        {where_sql}
        ORDER BY {order_by}
    """

    with get_connection() as conn:
        rows = conn.execute(query_sql, params).fetchall()
        cat_rows = conn.execute(
            "SELECT DISTINCT category FROM products ORDER BY category ASC"
        ).fetchall()

    items = [ProductOut(**dict(row)) for row in rows]
    categories = [str(row["category"]) for row in cat_rows]
    return CatalogResponse(items=items, total=len(items), categories=categories)


def get_product(product_id: int) -> ProductOut:
    """Return a single product by ID or raise 404."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, sku, name, category, description, price, stock, image_emoji
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product {product_id} not found",
        )
    return ProductOut(**dict(row))
