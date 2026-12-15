"""E2E tests for Catalog Health, Search, Filtering, Sorting, and Frontend Serving."""

from __future__ import annotations

from framework.assertions import (
    assert_error_response,
    assert_product_catalog_valid,
    assert_status,
)
from framework.client import StoreClient


def test_health_and_static_frontend_served(store_client: StoreClient) -> None:
    """Verify /health reports seeded counts and / serves the web UI."""
    health = store_client.catalog.health()
    assert_status(health, 200, "health")
    assert health.data["status"] == "ok"
    assert health.data["products_seeded"] == 12
    assert health.data["coupons_seeded"] == 5

    home = store_client.request("GET", "/")
    assert_status(home, 200, "root UI")
    assert "NovaCart" in home.text


def test_catalog_search_category_and_price_filters(store_client: StoreClient) -> None:
    """Verify keyword search, category filtering, price bounds, and in_stock_only."""
    all_resp = store_client.catalog.list_products()
    all_items = assert_product_catalog_valid(all_resp, min_items=12)
    assert any(p["stock"] == 0 for p in all_items)

    search_resp = store_client.catalog.list_products(q="headphones")
    matched = assert_product_catalog_valid(search_resp, min_items=1)
    assert all("headphone" in p["name"].lower() or "headphone" in p["description"].lower() for p in matched)

    elec_resp = store_client.catalog.list_products(category="Electronics", min_price=50, max_price=100)
    elec_items = assert_product_catalog_valid(elec_resp, min_items=2)
    assert all(p["category"] == "Electronics" and 50 <= p["price"] <= 100 for p in elec_items)

    in_stock_resp = store_client.catalog.list_products(in_stock_only=True)
    in_stock_items = assert_product_catalog_valid(in_stock_resp, min_items=11)
    assert all(p["stock"] > 0 for p in in_stock_items)


def test_catalog_sorting_and_product_detail(store_client: StoreClient) -> None:
    """Verify ascending/descending price sorting and single product lookup."""
    asc_resp = store_client.catalog.list_products(sort="price_asc")
    asc_items = assert_product_catalog_valid(asc_resp, min_items=12)
    prices_asc = [p["price"] for p in asc_items]
    assert prices_asc == sorted(prices_asc)

    desc_resp = store_client.catalog.list_products(sort="price_desc")
    desc_items = assert_product_catalog_valid(desc_resp, min_items=12)
    prices_desc = [p["price"] for p in desc_items]
    assert prices_desc == sorted(prices_desc, reverse=True)

    first_id = asc_items[0]["id"]
    detail = store_client.catalog.get_product(first_id)
    assert_status(detail, 200, "product detail")
    assert detail.data["id"] == first_id


def test_catalog_negative_paths(store_client: StoreClient) -> None:
    """Verify 404 on unknown product and 422 on invalid price bounds or sort key."""
    missing = store_client.catalog.get_product(99999)
    assert_error_response(missing, 404, "not found")

    bad_bounds = store_client.catalog.list_products(min_price=200, max_price=50)
    assert_error_response(bad_bounds, 422, "min_price")

    bad_sort = store_client.catalog.list_products(sort="invalid_sort")
    assert_error_response(bad_sort, 422, "Unsupported sort")
