"""API / Page-Object abstraction client for E2E automation against NovaCart."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx


@dataclass
class ApiResponse:
    """Normalized HTTP response wrapper capturing payload and latency."""

    method: str
    path: str
    status_code: int
    data: Any
    text: str
    elapsed_ms: float

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300


class _BaseDomainObject:
    def __init__(self, client: "StoreClient") -> None:
        self._client = client


class AuthPage(_BaseDomainObject):
    """Auth & session lifecycle operations."""

    def register(self, email: str, full_name: str, password: str) -> ApiResponse:
        resp = self._client.request(
            "POST",
            "/api/auth/register",
            json={"email": email, "full_name": full_name, "password": password},
        )
        if resp.ok and isinstance(resp.data, dict) and resp.data.get("access_token"):
            self._client.set_token(resp.data["access_token"])
        return resp

    def login(self, email: str, password: str) -> ApiResponse:
        resp = self._client.request(
            "POST",
            "/api/auth/login",
            json={"email": email, "password": password},
        )
        if resp.ok and isinstance(resp.data, dict) and resp.data.get("access_token"):
            self._client.set_token(resp.data["access_token"])
        return resp

    def me(self) -> ApiResponse:
        return self._client.request("GET", "/api/auth/me")

    def logout(self) -> None:
        self._client.set_token(None)


class CatalogPage(_BaseDomainObject):
    """Catalog search, filter, sort, and product detail operations."""

    def health(self) -> ApiResponse:
        return self._client.request("GET", "/health")

    def list_products(
        self,
        *,
        q: Optional[str] = None,
        category: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        in_stock_only: bool = False,
        sort: str = "id_asc",
    ) -> ApiResponse:
        params: dict[str, Any] = {"sort": sort}
        if q is not None:
            params["q"] = q
        if category is not None:
            params["category"] = category
        if min_price is not None:
            params["min_price"] = min_price
        if max_price is not None:
            params["max_price"] = max_price
        if in_stock_only:
            params["in_stock_only"] = "true"
        return self._client.request("GET", "/api/products", params=params)

    def get_product(self, product_id: int) -> ApiResponse:
        return self._client.request("GET", f"/api/products/{product_id}")

    def categories(self) -> ApiResponse:
        return self._client.request("GET", "/api/categories")


class CartPage(_BaseDomainObject):
    """Shopping cart manipulation and coupon operations."""

    def get(self) -> ApiResponse:
        return self._client.request("GET", "/api/cart")

    def add_item(self, product_id: int, quantity: int = 1) -> ApiResponse:
        return self._client.request(
            "POST",
            "/api/cart/items",
            json={"product_id": product_id, "quantity": quantity},
        )

    def update_item(self, product_id: int, quantity: int) -> ApiResponse:
        return self._client.request(
            "PATCH",
            f"/api/cart/items/{product_id}",
            json={"quantity": quantity},
        )

    def remove_item(self, product_id: int) -> ApiResponse:
        return self._client.request("DELETE", f"/api/cart/items/{product_id}")

    def clear(self) -> ApiResponse:
        return self._client.request("DELETE", "/api/cart")

    def apply_coupon(self, code: str) -> ApiResponse:
        return self._client.request("POST", "/api/cart/coupon", json={"code": code})

    def remove_coupon(self) -> ApiResponse:
        return self._client.request("DELETE", "/api/cart/coupon")

    def validate_coupon(self, code: str, subtotal: float) -> ApiResponse:
        return self._client.request(
            "POST",
            "/api/coupons/validate",
            json={"code": code, "subtotal": subtotal},
        )


class CheckoutPage(_BaseDomainObject):
    """Checkout submission and order history verification operations."""

    def submit(
        self,
        shipping_name: str = "QA Test Buyer",
        shipping_address: str = "742 Evergreen Terrace, Springfield, 62704",
        payment_last4: str = "4242",
    ) -> ApiResponse:
        return self._client.request(
            "POST",
            "/api/checkout",
            json={
                "shipping_name": shipping_name,
                "shipping_address": shipping_address,
                "payment_last4": payment_last4,
            },
        )

    def list_orders(self) -> ApiResponse:
        return self._client.request("GET", "/api/orders")

    def get_order(self, order_id: int) -> ApiResponse:
        return self._client.request("GET", f"/api/orders/{order_id}")


@dataclass
class StoreClient:
    """High-level E2E automation facade over an httpx/TestClient session."""

    session: httpx.Client
    token: Optional[str] = None
    history: list[ApiResponse] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.auth = AuthPage(self)
        self.catalog = CatalogPage(self)
        self.cart = CartPage(self)
        self.checkout = CheckoutPage(self)

    def set_token(self, token: Optional[str]) -> None:
        self.token = token

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> ApiResponse:
        req_headers = dict(headers or {})
        if self.token and "Authorization" not in req_headers:
            req_headers["Authorization"] = f"Bearer {self.token}"

        started = time.perf_counter()
        raw = self.session.request(method, path, json=json, params=params, headers=req_headers)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        try:
            parsed = raw.json()
        except Exception:
            parsed = None

        api_resp = ApiResponse(
            method=method.upper(),
            path=path,
            status_code=raw.status_code,
            data=parsed,
            text=raw.text,
            elapsed_ms=elapsed_ms,
        )
        self.history.append(api_resp)
        return api_resp
