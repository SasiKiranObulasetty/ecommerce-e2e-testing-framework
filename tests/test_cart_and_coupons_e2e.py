"""E2E tests for Shopping Cart Limits, Totals Math, and Coupon Rules."""

from __future__ import annotations

from framework.assertions import (
    assert_cart_math,
    assert_discount_math,
    assert_error_response,
    assert_status,
)
from framework.client import StoreClient


def _setup_user(client: StoreClient, email: str = "shopper@example.com") -> None:
    reg = client.auth.register(email, "Cart Shopper", "ShopperPass123")
    assert_status(reg, 201, "register shopper")


def _find_product(client: StoreClient, sku: str) -> dict:
    resp = client.catalog.list_products(q=sku)
    assert_status(resp, 200)
    for item in resp.data["items"]:
        if item["sku"] == sku:
            return item
    raise AssertionError(f"Seed product {sku} not found")


def test_cart_add_update_remove_and_math(store_client: StoreClient) -> None:
    """Verify add, cumulative add, quantity update, item removal, and shipping/tax math."""
    _setup_user(store_client)
    cable = _find_product(store_client, "ACCS-302")  # $18.50, stock 40
    lamp = _find_product(store_client, "HOME-201")   # $45.00, stock 18

    # Below $75 free shipping threshold -> $7.99 shipping + 8% tax.
    r1 = store_client.cart.add_item(cable["id"], 2)
    assert_status(r1, 200, "add cable x2")
    assert_cart_math(r1.data)
    assert r1.data["shipping_amount"] == 7.99

    # Add lamp ($45.00) -> subtotal $82.00 >= $75 -> free shipping ($0.00).
    r2 = store_client.cart.add_item(lamp["id"], 1)
    assert_status(r2, 200, "add lamp")
    assert_cart_math(r2.data)
    assert r2.data["shipping_amount"] == 0.0

    # Update cable qty to 1 -> subtotal drops to $63.50 -> shipping returns to $7.99.
    r3 = store_client.cart.update_item(cable["id"], 1)
    assert_status(r3, 200, "update cable qty")
    assert_cart_math(r3.data)
    assert r3.data["shipping_amount"] == 7.99

    # Remove lamp -> only cable left, then clear cart.
    r4 = store_client.cart.remove_item(lamp["id"])
    assert_status(r4, 200, "remove lamp")
    assert len(r4.data["items"]) == 1

    r5 = store_client.cart.clear()
    assert_status(r5, 200, "clear cart")
    assert r5.data["item_count"] == 0
    assert_cart_math(r5.data)


def test_cart_stock_and_quantity_limits(store_client: StoreClient) -> None:
    """Verify cart enforces out-of-stock, available stock, cumulative stock, and max line limit."""
    _setup_user(store_client, "limits@example.com")

    out_of_stock = _find_product(store_client, "HOME-204")  # stock = 0
    assert_error_response(
        store_client.cart.add_item(out_of_stock["id"], 1),
        400,
        "out of stock",
    )

    hoodie = _find_product(store_client, "APRL-401")  # stock = 5
    assert_error_response(
        store_client.cart.add_item(hoodie["id"], 6),
        400,
        "exceeds available stock",
    )

    # Add 3, then try adding 3 more (cumulative 6 > stock 5).
    assert_status(store_client.cart.add_item(hoodie["id"], 3), 200)
    assert_error_response(
        store_client.cart.add_item(hoodie["id"], 3),
        400,
        "exceeds available stock",
    )

    # Enforce per-line limit of 20 on high-stock item (ACCS-302 has stock 40).
    cable = _find_product(store_client, "ACCS-302")
    assert_error_response(
        store_client.cart.add_item(cable["id"], 21),
        400,
        "Maximum 20 units",
    )

    # Nonexistent product returns 404; invalid quantity 0 on add returns 422.
    assert_error_response(store_client.cart.add_item(999999, 1), 404, "not found")
    assert_status(store_client.cart.add_item(cable["id"], 0), 422)


def test_coupon_percent_and_fixed_discounts_and_auto_invalidation(store_client: StoreClient) -> None:
    """Verify SAVE10, FLAT20, VIP25 cap math and auto-clearing when subtotal drops below minimum."""
    _setup_user(store_client, "coupons@example.com")
    headphones = _find_product(store_client, "ELEC-101")  # $149.99
    cable = _find_product(store_client, "ACCS-302")       # $18.50

    # Add 1x headphones ($149.99) + 1x cable ($18.50) = $168.49.
    assert_status(store_client.cart.add_item(headphones["id"], 1), 200)
    r_add = store_client.cart.add_item(cable["id"], 1)
    assert_status(r_add, 200)

    # Apply VIP25 (25% off, min $150, max discount $75).
    vip = store_client.cart.apply_coupon("vip25")
    assert_status(vip, 200, "apply VIP25")
    assert vip.data["coupon_code"] == "VIP25"
    assert_discount_math(vip.data, discount_type="percent", discount_value=25.0, max_discount=75.0)
    assert_cart_math(vip.data)

    # Apply FLAT20 ($20 off, min $100).
    flat = store_client.cart.apply_coupon("FLAT20")
    assert_status(flat, 200, "apply FLAT20")
    assert_discount_math(flat.data, discount_type="fixed", discount_value=20.0)
    assert_cart_math(flat.data)

    # Remove headphones -> subtotal drops to $18.50 (< $100 min for FLAT20) -> auto-cleared!
    reduced = store_client.cart.remove_item(headphones["id"])
    assert_status(reduced, 200, "remove headphones")
    assert reduced.data["coupon_code"] is None
    assert reduced.data["discount_amount"] == 0.0
    assert_cart_math(reduced.data)


def test_coupon_negative_paths(store_client: StoreClient) -> None:
    """Verify expired, inactive, unknown, empty-cart, and minimum-not-met coupons fail cleanly."""
    _setup_user(store_client, "badcoupon@example.com")
    cable = _find_product(store_client, "ACCS-302")  # $18.50

    # Empty cart cannot apply coupon.
    assert_error_response(store_client.cart.apply_coupon("SAVE10"), 400, "empty cart")

    # Add 1x cable ($18.50) -> below SAVE10 min $50.
    assert_status(store_client.cart.add_item(cable["id"], 1), 200)
    assert_error_response(store_client.cart.apply_coupon("SAVE10"), 400, "minimum subtotal")

    # Expired, inactive, and nonexistent coupons.
    assert_error_response(store_client.cart.apply_coupon("EXPIRED50"), 400, "expired")
    assert_error_response(store_client.cart.apply_coupon("INACTIVE15"), 400, "inactive")
    assert_error_response(store_client.cart.apply_coupon("NOPE999"), 404, "does not exist")


def test_standalone_coupon_validation_and_removal(store_client: StoreClient) -> None:
    """Verify /api/coupons/validate preview math and removing an applied cart coupon."""
    val_resp = store_client.cart.validate_coupon("SAVE10", 120.0)
    assert_status(val_resp, 200, "validate SAVE10")
    assert val_resp.data["valid"] is True
    assert val_resp.data["discount_amount"] == 12.0

    _setup_user(store_client, "removecoupon@example.com")
    keyboard = _find_product(store_client, "ELEC-102")  # $89.50
    assert_status(store_client.cart.add_item(keyboard["id"], 1), 200)
    applied = store_client.cart.apply_coupon("SAVE10")
    assert_status(applied, 200)
    assert applied.data["discount_amount"] == 8.95

    removed = store_client.cart.remove_coupon()
    assert_status(removed, 200, "remove coupon")
    assert removed.data["coupon_code"] is None
    assert removed.data["discount_amount"] == 0.0
    assert_cart_math(removed.data)

