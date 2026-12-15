"""Coupon validation and discount computation services."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from fastapi import HTTPException, status

from backend.db import get_connection
from backend.models import CouponOut


def _parse_utc(ts: str) -> datetime:
    normalized = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_coupon_with_conn(conn: sqlite3.Connection, code: str, subtotal: float) -> CouponOut:
    """Validate coupon rules against a subtotal using an active DB connection."""
    normalized_code = code.strip().upper()
    row = conn.execute(
        """
        SELECT code, discount_type, discount_value, min_subtotal, max_discount,
               active, expires_at, usage_limit, used_count
        FROM coupons
        WHERE code = ?
        """,
        (normalized_code,),
    ).fetchone()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Coupon code '{normalized_code}' does not exist",
        )

    if not bool(row["active"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Coupon '{normalized_code}' is currently inactive",
        )

    if _parse_utc(row["expires_at"]) <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Coupon '{normalized_code}' has expired",
        )

    if int(row["used_count"]) >= int(row["usage_limit"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Coupon '{normalized_code}' has reached its usage limit",
        )

    min_subtotal = float(row["min_subtotal"])
    if subtotal < min_subtotal:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Coupon '{normalized_code}' requires a minimum subtotal of "
                f"${min_subtotal:.2f} (current subtotal: ${subtotal:.2f})"
            ),
        )

    discount_type = row["discount_type"]
    discount_value = float(row["discount_value"])
    max_discount = float(row["max_discount"]) if row["max_discount"] is not None else None

    if discount_type == "percent":
        raw_discount = subtotal * (discount_value / 100.0)
        if max_discount is not None:
            raw_discount = min(raw_discount, max_discount)
    else:
        raw_discount = discount_value

    discount_amount = round(min(max(0.0, raw_discount), subtotal), 2)

    return CouponOut(
        code=row["code"],
        discount_type=discount_type,
        discount_value=discount_value,
        min_subtotal=min_subtotal,
        max_discount=max_discount,
        discount_amount=discount_amount,
        valid=True,
    )


def validate_coupon(code: str, subtotal: float) -> CouponOut:
    """Validate a coupon code for a given subtotal."""
    with get_connection() as conn:
        return validate_coupon_with_conn(conn, code, subtotal)
