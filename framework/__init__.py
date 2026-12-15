"""Modular E2E/API Automation Framework for NovaCart E-Commerce Store."""

from framework.assertions import (
    assert_cart_math,
    assert_discount_math,
    assert_error_response,
    assert_order_matches_cart,
    assert_product_catalog_valid,
    assert_status,
    assert_stock_decremented,
)
from framework.client import ApiResponse, StoreClient
from framework.reporter import (
    TestCaseRecord,
    build_report_payload,
    generate_html_report,
    generate_json_report,
)

__all__ = [
    "ApiResponse",
    "StoreClient",
    "TestCaseRecord",
    "assert_cart_math",
    "assert_discount_math",
    "assert_error_response",
    "assert_order_matches_cart",
    "assert_product_catalog_valid",
    "assert_status",
    "assert_stock_decremented",
    "build_report_payload",
    "generate_html_report",
    "generate_json_report",
]
