"""Reusable domain assertions for E-Commerce E2E and API verification."""

from __future__ import annotations

from typing import Optional

from framework.client import ApiResponse


def assert_status(resp: ApiResponse, expected_status: int, context: str = "") -> None:
    """Assert HTTP status code with full request/response diagnostics."""
    prefix = f"[{context}] " if context else ""
    assert resp.status_code == expected_status, (
        f"{prefix}{resp.method} {resp.path} expected HTTP {expected_status}, "
        f"got {resp.status_code}. Body: {resp.text}"
    )


def assert_error_response(
    resp: ApiResponse,
    expected_status: int,
    expected_substring: Optional[str] = None,
) -> None:
    """Assert negative-path HTTP status and optional error detail substring."""
    assert_status(resp, expected_status, context="negative-path")
    assert isinstance(resp.data, dict) and "detail" in resp.data, (
        f"Expected JSON error body with 'detail', got: {resp.text}"
    )
    if expected_substring is not None:
        detail = str(resp.data["detail"]).lower()
        assert expected_substring.lower() in detail, (
            f"Expected '{expected_substring}' in error detail '{resp.data['detail']}'"
        )


def assert_product_catalog_valid(resp: ApiResponse, min_items: int = 1) -> list[dict]:
    """Assert catalog payload structure and return product items."""
    assert_status(resp, 200, context="catalog")
    assert isinstance(resp.data, dict), "Catalog response must be a JSON object"
    items = resp.data.get("items")
    assert isinstance(items, list) and len(items) >= min_items, (
        f"Expected at least {min_items} catalog items, got {len(items) if isinstance(items, list) else items}"
    )
    required_keys = {"id", "sku", "name", "category", "price", "stock"}
    for item in items:
        missing = required_keys - set(item.keys())
        assert not missing, f"Product missing keys {missing}: {item}"
        assert item["price"] >= 0
        assert item["stock"] >= 0
    return items


def assert_cart_math(
    cart_data: dict,
    *,
    tax_rate: float = 0.08,
    free_shipping_threshold: float = 75.0,
    flat_shipping: float = 7.99,
) -> None:
    """Verify subtotal, discount, shipping, tax, and grand total math invariants."""
    items = cart_data.get("items", [])
    expected_subtotal = round(sum(i["unit_price"] * i["quantity"] for i in items), 2)
    assert cart_data["subtotal"] == expected_subtotal, (
        f"Subtotal mismatch: got {cart_data['subtotal']}, expected {expected_subtotal}"
    )

    for item in items:
        expected_line = round(item["unit_price"] * item["quantity"], 2)
        assert item["line_total"] == expected_line, (
            f"Line total mismatch for {item['sku']}: got {item['line_total']}, expected {expected_line}"
        )

    discount = cart_data["discount_amount"]
    discounted_sub = round(max(0.0, expected_subtotal - discount), 2)
    expected_shipping = (
        0.0 if (expected_subtotal == 0.0 or discounted_sub >= free_shipping_threshold) else flat_shipping
    )
    expected_tax = round(discounted_sub * tax_rate, 2)
    expected_total = round(discounted_sub + expected_shipping + expected_tax, 2)

    assert cart_data["shipping_amount"] == expected_shipping, (
        f"Shipping mismatch: got {cart_data['shipping_amount']}, expected {expected_shipping}"
    )
    assert cart_data["tax_amount"] == expected_tax, (
        f"Tax mismatch: got {cart_data['tax_amount']}, expected {expected_tax}"
    )
    assert cart_data["total_amount"] == expected_total, (
        f"Total mismatch: got {cart_data['total_amount']}, expected {expected_total}"
    )


def assert_discount_math(
    cart_data: dict,
    *,
    discount_type: str,
    discount_value: float,
    max_discount: Optional[float] = None,
) -> None:
    """Verify coupon discount calculation on a cart response."""
    subtotal = cart_data["subtotal"]
    if discount_type == "percent":
        raw = subtotal * (discount_value / 100.0)
        if max_discount is not None:
            raw = min(raw, max_discount)
    else:
        raw = discount_value
    expected = round(min(max(0.0, raw), subtotal), 2)
    assert cart_data["discount_amount"] == expected, (
        f"Discount mismatch: got {cart_data['discount_amount']}, expected {expected}"
    )


def assert_order_matches_cart(order_data: dict, cart_snapshot: dict) -> None:
    """Assert that a created order accurately mirrors the pre-checkout cart snapshot."""
    for field_name in ("subtotal", "discount_amount", "shipping_amount", "tax_amount", "total_amount", "coupon_code"):
        assert order_data[field_name] == cart_snapshot[field_name], (
            f"Order {field_name} ({order_data[field_name]}) != Cart {field_name} ({cart_snapshot[field_name]})"
        )
    assert len(order_data["items"]) == len(cart_snapshot["items"]), (
        "Order item count does not match cart snapshot"
    )
    for ord_item, cart_item in zip(order_data["items"], cart_snapshot["items"]):
        assert ord_item["product_id"] == cart_item["product_id"]
        assert ord_item["quantity"] == cart_item["quantity"]
        assert ord_item["line_total"] == cart_item["line_total"]


def assert_stock_decremented(before_stock: int, after_stock: int, quantity_purchased: int) -> None:
    """Assert inventory decreased by exact purchased quantity."""
    expected = before_stock - quantity_purchased
    assert after_stock == expected, (
        f"Inventory mismatch: before={before_stock}, purchased={quantity_purchased}, "
        f"expected after={expected}, got {after_stock}"
    )
