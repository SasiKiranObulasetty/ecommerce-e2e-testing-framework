"""Atomic checkout, stock deduction, and order history services."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import HTTPException, status

from backend.db import get_connection
from backend.models import CheckoutRequest, OrderItemOut, OrderListOut, OrderOut
from backend.services.cart_service import compute_order_totals
from backend.services.coupon_service import validate_coupon_with_conn


def _assemble_order(conn, order_row) -> OrderOut:
    item_rows = conn.execute(
        """
        SELECT product_id, sku, product_name, unit_price, quantity, line_total
        FROM order_items
        WHERE order_id = ?
        ORDER BY id ASC
        """,
        (order_row["id"],),
    ).fetchall()

    return OrderOut(
        id=int(order_row["id"]),
        order_number=order_row["order_number"],
        user_id=int(order_row["user_id"]),
        status=order_row["status"],
        coupon_code=order_row["coupon_code"],
        subtotal=float(order_row["subtotal"]),
        discount_amount=float(order_row["discount_amount"]),
        shipping_amount=float(order_row["shipping_amount"]),
        tax_amount=float(order_row["tax_amount"]),
        total_amount=float(order_row["total_amount"]),
        shipping_name=order_row["shipping_name"],
        shipping_address=order_row["shipping_address"],
        payment_last4=order_row["payment_last4"],
        created_at=order_row["created_at"],
        items=[
            OrderItemOut(
                product_id=int(r["product_id"]),
                sku=r["sku"],
                product_name=r["product_name"],
                unit_price=float(r["unit_price"]),
                quantity=int(r["quantity"]),
                line_total=float(r["line_total"]),
            )
            for r in item_rows
        ],
    )


def process_checkout(user_id: int, payload: CheckoutRequest) -> OrderOut:
    """Execute atomic checkout: validate cart, deduct stock, snapshot order, clear cart."""
    now_iso = datetime.now(timezone.utc).isoformat()
    order_number = f"ORD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"

    with get_connection() as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")

            cart_row = conn.execute(
                "SELECT coupon_code FROM carts WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            coupon_code = cart_row["coupon_code"] if cart_row else None

            cart_rows = conn.execute(
                """
                SELECT ci.product_id, ci.quantity, p.sku, p.name, p.price, p.stock
                FROM cart_items ci
                JOIN products p ON p.id = ci.product_id
                WHERE ci.user_id = ?
                ORDER BY ci.id ASC
                """,
                (user_id,),
            ).fetchall()

            if not cart_rows:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot checkout with an empty cart",
                )

            subtotal = 0.0
            line_snapshots: list[tuple[int, str, str, float, int, float]] = []

            for row in cart_rows:
                product_id = int(row["product_id"])
                qty = int(row["quantity"])
                unit_price = float(row["price"])
                line_total = round(unit_price * qty, 2)

                # Atomic conditional stock deduction guards against concurrent overselling.
                deduct = conn.execute(
                    "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?",
                    (qty, product_id, qty),
                )
                if deduct.rowcount == 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            f"Insufficient stock during checkout for '{row['name']}' "
                            f"(requested {qty}, available {int(row['stock'])})"
                        ),
                    )

                subtotal = round(subtotal + line_total, 2)
                line_snapshots.append(
                    (product_id, row["sku"], row["name"], unit_price, qty, line_total)
                )

            discount_amount = 0.0
            applied_coupon: str | None = None
            if coupon_code:
                coupon_eval = validate_coupon_with_conn(conn, coupon_code, subtotal)
                usage_update = conn.execute(
                    """
                    UPDATE coupons
                    SET used_count = used_count + 1
                    WHERE code = ? AND used_count < usage_limit
                    """,
                    (coupon_eval.code,),
                )
                if usage_update.rowcount == 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Coupon '{coupon_eval.code}' usage limit reached",
                    )
                discount_amount = coupon_eval.discount_amount
                applied_coupon = coupon_eval.code

            clamped_discount, shipping, tax, total = compute_order_totals(subtotal, discount_amount)

            order_cursor = conn.execute(
                """
                INSERT INTO orders (
                    order_number, user_id, status, coupon_code,
                    subtotal, discount_amount, shipping_amount, tax_amount, total_amount,
                    shipping_name, shipping_address, payment_last4, created_at
                )
                VALUES (?, ?, 'confirmed', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_number,
                    user_id,
                    applied_coupon,
                    subtotal,
                    clamped_discount,
                    shipping,
                    tax,
                    total,
                    payload.shipping_name,
                    payload.shipping_address,
                    payload.payment_last4,
                    now_iso,
                ),
            )
            order_id = int(order_cursor.lastrowid)

            for product_id, sku, name, unit_price, qty, line_total in line_snapshots:
                conn.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, sku, product_name, unit_price, quantity, line_total
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (order_id, product_id, sku, name, unit_price, qty, line_total),
                )

            conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
            conn.execute(
                "UPDATE carts SET coupon_code = NULL, updated_at = ? WHERE user_id = ?",
                (now_iso, user_id),
            )
            conn.commit()

            order_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
            return _assemble_order(conn, order_row)
        except Exception:
            conn.rollback()
            raise


def list_orders(user_id: int) -> OrderListOut:
    """Return all orders belonging to the user ordered newest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
        orders = [_assemble_order(conn, row) for row in rows]
    return OrderListOut(orders=orders, total=len(orders))


def get_order(user_id: int, order_id: int) -> OrderOut:
    """Fetch a single order, enforcing ownership (404 if absent, 403 if another user's)."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Order {order_id} not found",
            )
        if int(row["user_id"]) != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this order",
            )
        return _assemble_order(conn, row)
