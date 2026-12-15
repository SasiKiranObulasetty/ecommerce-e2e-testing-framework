"""E2E tests for Atomic Checkout, Inventory Deduction, Concurrency Guards, and Order History."""

from __future__ import annotations

from framework.assertions import (
    assert_cart_math,
    assert_error_response,
    assert_order_matches_cart,
    assert_status,
    assert_stock_decremented,
)
from framework.client import StoreClient


def _find_product(client: StoreClient, sku: str) -> dict:
    resp = client.catalog.list_products(q=sku)
    assert_status(resp, 200)
    for item in resp.data["items"]:
        if item["sku"] == sku:
            return item
    raise AssertionError(f"Product {sku} not found")


def test_full_purchase_journey_e2e(store_client: StoreClient) -> None:
    """End-to-end: register -> browse -> add -> apply SAVE10 -> checkout -> verify stock & order history."""
    assert_status(
        store_client.auth.register("buyer@example.com", "E2E Buyer", "SecurePass123"),
        201,
    )

    keyboard = _find_product(store_client, "ELEC-102")  # $89.50, stock 20
    initial_stock = keyboard["stock"]

    assert_status(store_client.cart.add_item(keyboard["id"], 2), 200)
    cart_resp = store_client.cart.apply_coupon("SAVE10")
    assert_status(cart_resp, 200)
    assert_cart_math(cart_resp.data)
    cart_snapshot = cart_resp.data

    order_resp = store_client.checkout.submit(
        shipping_name="E2E Buyer",
        shipping_address="100 Automation Way, Austin, TX 78701",
        payment_last4="4242",
    )
    assert_status(order_resp, 201, "checkout")
    order = order_resp.data
    assert order["status"] == "confirmed"
    assert order["order_number"].startswith("ORD-")
    assert_order_matches_cart(order, cart_snapshot)

    # Cart must be cleared after successful checkout.
    post_cart = store_client.cart.get()
    assert_status(post_cart, 200)
    assert post_cart.data["item_count"] == 0
    assert post_cart.data["coupon_code"] is None

    # Inventory must be atomically decremented.
    updated_product = store_client.catalog.get_product(keyboard["id"])
    assert_status(updated_product, 200)
    assert_stock_decremented(initial_stock, updated_product.data["stock"], 2)

    # Order must appear in order history and detail endpoint.
    history = store_client.checkout.list_orders()
    assert_status(history, 200)
    assert history.data["total"] == 1
    assert history.data["orders"][0]["id"] == order["id"]

    detail = store_client.checkout.get_order(order["id"])
    assert_status(detail, 200)
    assert detail.data["order_number"] == order["order_number"]


def test_atomic_stock_contention_between_two_buyers(make_client) -> None:
    """Two users put limited-stock item in cart; second checkout must fail without negative stock."""
    buyer_a = make_client()
    buyer_b = make_client()
    assert_status(buyer_a.auth.register("a@example.com", "Buyer A", "Password123"), 201)
    assert_status(buyer_b.auth.register("b@example.com", "Buyer B", "Password123"), 201)

    hoodie = _find_product(buyer_a, "APRL-401")  # stock = 5
    assert hoodie["stock"] == 5

    # Both buyers add 4 units to their respective carts while stock is 5.
    assert_status(buyer_a.cart.add_item(hoodie["id"], 4), 200)
    assert_status(buyer_b.cart.add_item(hoodie["id"], 4), 200)

    # Buyer A checks out first -> stock drops from 5 to 1.
    assert_status(buyer_a.checkout.submit(), 201)

    # Buyer B checks out second -> atomic stock guard rejects with 400 and leaves stock at 1.
    fail_resp = buyer_b.checkout.submit()
    assert_error_response(fail_resp, 400, "Insufficient stock")

    product_after = buyer_a.catalog.get_product(hoodie["id"])
    assert_status(product_after, 200)
    assert product_after.data["stock"] == 1


def test_checkout_negative_paths_and_order_ownership(make_client) -> None:
    """Verify empty cart checkout, bad card digits, 404 order, and 403 cross-user order access."""
    user1 = make_client()
    user2 = make_client()
    assert_status(user1.auth.register("u1@example.com", "User One", "Password123"), 201)
    assert_status(user2.auth.register("u2@example.com", "User Two", "Password123"), 201)

    # Empty cart checkout -> 400.
    assert_error_response(user1.checkout.submit(), 400, "empty cart")

    # Add item, then submit invalid payment_last4 -> 422.
    item = _find_product(user1, "HOME-201")
    assert_status(user1.cart.add_item(item["id"], 1), 200)
    bad_card = user1.checkout.submit(payment_last4="abcd")
    assert_status(bad_card, 422, "invalid card digits")

    # Valid checkout by User 1.
    ord1 = user1.checkout.submit()
    assert_status(ord1, 201)
    order_id = ord1.data["id"]

    # User 2 cannot read User 1's order -> 403 Forbidden.
    forbidden = user2.checkout.get_order(order_id)
    assert_error_response(forbidden, 403, "permission")

    # Nonexistent order -> 404 Not Found.
    missing = user1.checkout.get_order(999999)
    assert_error_response(missing, 404, "not found")
