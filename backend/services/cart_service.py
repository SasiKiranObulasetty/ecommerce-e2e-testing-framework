"""Shopping cart management, quantity limits, coupon application, and pricing math."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from fastapi import HTTPException, status

from backend.config import (
    FLAT_SHIPPING_FEE,
    FREE_SHIPPING_THRESHOLD,
    MAX_LINE_QUANTITY,
    TAX_RATE,
)
from backend.db import get_connection
from backend.models import CartItemOut, CartOut
from backend.services.coupon_service import validate_coupon_with_conn


def compute_order_totals(subtotal: float, discount_amount: float) -> tuple[float, float, float, float]:
    """Compute (discount_amount, shipping_amount, tax_amount, total_amount) deterministically."""
    clamped_discount = round(min(max(0.0, discount_amount), subtotal), 2)
    discounted_subtotal = round(max(0.0, subtotal - clamped_discount), 2)

    if subtotal <= 0.0:
        shipping = 0.0
    elif discounted_subtotal >= FREE_SHIPPING_THRESHOLD:
        shipping = 0.0
    else:
        shipping = FLAT_SHIPPING_FEE

    tax = round(discounted_subtotal * TAX_RATE, 2)
    total = round(discounted_subtotal + shipping + tax, 2)
    return clamped_discount, round(shipping, 2), tax, total


def _ensure_cart_row(conn: sqlite3.Connection, user_id: int) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT OR IGNORE INTO carts (user_id, coupon_code, updated_at) VALUES (?, NULL, ?)",
        (user_id, now_iso),
    )


def build_cart_response(conn: sqlite3.Connection, user_id: int) -> CartOut:
    """Read current cart items and compute totals, clearing invalid stale coupons."""
    _ensure_cart_row(conn, user_id)
    cart_row = conn.execute(
        "SELECT coupon_code FROM carts WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    coupon_code = cart_row["coupon_code"] if cart_row else None

    rows = conn.execute(
        """
        SELECT ci.product_id, ci.quantity, p.sku, p.name, p.category,
               p.image_emoji, p.price AS unit_price, p.stock AS stock_available
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        WHERE ci.user_id = ?
        ORDER BY ci.id ASC
        """,
        (user_id,),
    ).fetchall()

    items: list[CartItemOut] = []
    subtotal = 0.0
    item_count = 0

    for row in rows:
        qty = int(row["quantity"])
        unit_price = float(row["unit_price"])
        line_total = round(unit_price * qty, 2)
        subtotal = round(subtotal + line_total, 2)
        item_count += qty
        items.append(
            CartItemOut(
                product_id=int(row["product_id"]),
                sku=row["sku"],
                name=row["name"],
                category=row["category"],
                image_emoji=row["image_emoji"],
                unit_price=unit_price,
                quantity=qty,
                stock_available=int(row["stock_available"]),
                line_total=line_total,
            )
        )

    discount_amount = 0.0
    active_coupon: str | None = None
    if coupon_code and subtotal > 0:
        try:
            coupon_eval = validate_coupon_with_conn(conn, coupon_code, subtotal)
            discount_amount = coupon_eval.discount_amount
            active_coupon = coupon_eval.code
        except HTTPException:
            # Clear stale coupon automatically if cart subtotal no longer qualifies.
            conn.execute(
                "UPDATE carts SET coupon_code = NULL, updated_at = ? WHERE user_id = ?",
                (datetime.now(timezone.utc).isoformat(), user_id),
            )
            conn.commit()
    elif coupon_code and subtotal <= 0:
        conn.execute(
            "UPDATE carts SET coupon_code = NULL, updated_at = ? WHERE user_id = ?",
            (datetime.now(timezone.utc).isoformat(), user_id),
        )
        conn.commit()

    clamped_discount, shipping, tax, total = compute_order_totals(subtotal, discount_amount)
    return CartOut(
        items=items,
        item_count=item_count,
        coupon_code=active_coupon,
        subtotal=subtotal,
        discount_amount=clamped_discount,
        shipping_amount=shipping,
        tax_amount=tax,
        total_amount=total,
        free_shipping_threshold=FREE_SHIPPING_THRESHOLD,
    )


def get_cart(user_id: int) -> CartOut:
    """Return the authenticated user's cart."""
    with get_connection() as conn:
        return build_cart_response(conn, user_id)


def _validate_target_quantity(stock: int, target_qty: int, product_name: str) -> None:
    if stock <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Product '{product_name}' is currently out of stock",
        )
    if target_qty > MAX_LINE_QUANTITY:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {MAX_LINE_QUANTITY} units allowed per line item",
        )
    if target_qty > stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Requested quantity ({target_qty}) exceeds available stock ({stock}) for '{product_name}'",
        )


def add_cart_item(user_id: int, product_id: int, quantity: int) -> CartOut:
    """Add quantity of a product to the user's cart with stock & limit enforcement."""
    with get_connection() as conn:
        _ensure_cart_row(conn, user_id)
        product = conn.execute(
            "SELECT id, name, stock FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if product is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product {product_id} not found",
            )

        existing = conn.execute(
            "SELECT quantity FROM cart_items WHERE user_id = ? AND product_id = ?",
            (user_id, product_id),
        ).fetchone()
        current_qty = int(existing["quantity"]) if existing else 0
        target_qty = current_qty + quantity

        _validate_target_quantity(int(product["stock"]), target_qty, product["name"])

        if existing:
            conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE user_id = ? AND product_id = ?",
                (target_qty, user_id, product_id),
            )
        else:
            conn.execute(
                "INSERT INTO cart_items (user_id, product_id, quantity) VALUES (?, ?, ?)",
                (user_id, product_id, target_qty),
            )
        conn.execute(
            "UPDATE carts SET updated_at = ? WHERE user_id = ?",
            (datetime.now(timezone.utc).isoformat(), user_id),
        )
        conn.commit()
        return build_cart_response(conn, user_id)


def update_cart_item(user_id: int, product_id: int, quantity: int) -> CartOut:
    """Set exact quantity of a cart item, or remove it if quantity == 0."""
    with get_connection() as conn:
        _ensure_cart_row(conn, user_id)
        existing = conn.execute(
            "SELECT quantity FROM cart_items WHERE user_id = ? AND product_id = ?",
            (user_id, product_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product {product_id} is not in your cart",
            )

        if quantity == 0:
            conn.execute(
                "DELETE FROM cart_items WHERE user_id = ? AND product_id = ?",
                (user_id, product_id),
            )
        else:
            product = conn.execute(
                "SELECT id, name, stock FROM products WHERE id = ?",
                (product_id,),
            ).fetchone()
            if product is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Product {product_id} not found",
                )
            _validate_target_quantity(int(product["stock"]), quantity, product["name"])
            conn.execute(
                "UPDATE cart_items SET quantity = ? WHERE user_id = ? AND product_id = ?",
                (quantity, user_id, product_id),
            )

        conn.execute(
            "UPDATE carts SET updated_at = ? WHERE user_id = ?",
            (datetime.now(timezone.utc).isoformat(), user_id),
        )
        conn.commit()
        return build_cart_response(conn, user_id)


def remove_cart_item(user_id: int, product_id: int) -> CartOut:
    """Remove a specific product from the user's cart."""
    return update_cart_item(user_id, product_id, 0)


def clear_cart(user_id: int) -> CartOut:
    """Remove all items and any applied coupon from the user's cart."""
    with get_connection() as conn:
        _ensure_cart_row(conn, user_id)
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
        conn.execute(
            "UPDATE carts SET coupon_code = NULL, updated_at = ? WHERE user_id = ?",
            (datetime.now(timezone.utc).isoformat(), user_id),
        )
        conn.commit()
        return build_cart_response(conn, user_id)


def apply_coupon_to_cart(user_id: int, code: str) -> CartOut:
    """Validate and attach a coupon code to the user's cart."""
    with get_connection() as conn:
        cart = build_cart_response(conn, user_id)
        if not cart.items:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot apply a coupon to an empty cart",
            )
        coupon = validate_coupon_with_conn(conn, code, cart.subtotal)
        conn.execute(
            "UPDATE carts SET coupon_code = ?, updated_at = ? WHERE user_id = ?",
            (coupon.code, datetime.now(timezone.utc).isoformat(), user_id),
        )
        conn.commit()
        return build_cart_response(conn, user_id)


def remove_coupon_from_cart(user_id: int) -> CartOut:
    """Detach any coupon from the user's cart."""
    with get_connection() as conn:
        _ensure_cart_row(conn, user_id)
        conn.execute(
            "UPDATE carts SET coupon_code = NULL, updated_at = ? WHERE user_id = ?",
            (datetime.now(timezone.utc).isoformat(), user_id),
        )
        conn.commit()
        return build_cart_response(conn, user_id)
