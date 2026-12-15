"""FastAPI application entrypoint for the target E-Commerce Store."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR
from backend.db import get_connection, init_db
from backend.models import (
    AuthResponse,
    CartCouponApply,
    CartItemAdd,
    CartItemUpdate,
    CartOut,
    CatalogResponse,
    CheckoutRequest,
    CouponOut,
    CouponValidateRequest,
    HealthOut,
    LoginRequest,
    OrderListOut,
    OrderOut,
    ProductOut,
    RegisterRequest,
    UserPublic,
)
from backend.services import (
    auth_service,
    cart_service,
    catalog_service,
    checkout_service,
    coupon_service,
)

bearer_scheme = HTTPBearer(auto_error=False)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema and seed catalog/coupons idempotently at startup."""
    init_db()
    yield


app = FastAPI(
    title="NovaCart E-Commerce Store",
    description="Target E-Commerce Store application with Auth, Search, Cart, Coupons, Atomic Checkout, and Order History.",
    version="1.0.0",
    lifespan=lifespan,
)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> UserPublic:
    """Authenticate Bearer token and return the active user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    payload = auth_service.decode_access_token(credentials.credentials)
    return auth_service.get_user_by_id(int(payload["sub"]))


@app.get("/health", response_model=HealthOut, tags=["System"])
def health_check() -> HealthOut:
    """Verify database connectivity and seed counts."""
    init_db()
    with get_connection() as conn:
        products_seeded = int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])
        coupons_seeded = int(conn.execute("SELECT COUNT(*) FROM coupons").fetchone()[0])
    return HealthOut(
        status="ok",
        service="ecommerce-store",
        products_seeded=products_seeded,
        coupons_seeded=coupons_seeded,
    )


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(payload: RegisterRequest) -> AuthResponse:
    """Register a new customer account."""
    return auth_service.register_user(payload)


@app.post("/api/auth/login", response_model=AuthResponse, tags=["Auth"])
def login(payload: LoginRequest) -> AuthResponse:
    """Authenticate an existing customer account."""
    return auth_service.login_user(payload)


@app.get("/api/auth/me", response_model=UserPublic, tags=["Auth"])
def get_me(current_user: UserPublic = Depends(get_current_user)) -> UserPublic:
    """Return the authenticated customer profile."""
    return current_user


@app.get("/api/products", response_model=CatalogResponse, tags=["Catalog"])
def list_products(
    q: Optional[str] = Query(default=None, description="Search keyword for name, description, or SKU"),
    category: Optional[str] = Query(default=None, description="Exact category filter"),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    in_stock_only: bool = Query(default=False),
    sort: str = Query(default="id_asc", description="id_asc, price_asc, price_desc, name_asc"),
) -> CatalogResponse:
    """Search, filter, and sort store products."""
    return catalog_service.list_products(
        q=q,
        category=category,
        min_price=min_price,
        max_price=max_price,
        in_stock_only=in_stock_only,
        sort=sort,
    )


@app.get("/api/products/{product_id}", response_model=ProductOut, tags=["Catalog"])
def get_product(product_id: int) -> ProductOut:
    """Fetch a single product by ID."""
    return catalog_service.get_product(product_id)


@app.get("/api/categories", response_model=list[str], tags=["Catalog"])
def list_categories() -> list[str]:
    """Return distinct product categories."""
    return catalog_service.list_products().categories


@app.get("/api/cart", response_model=CartOut, tags=["Cart"])
def get_cart(current_user: UserPublic = Depends(get_current_user)) -> CartOut:
    """Fetch the authenticated user's cart."""
    return cart_service.get_cart(current_user.id)


@app.post("/api/cart/items", response_model=CartOut, tags=["Cart"])
def add_to_cart(
    payload: CartItemAdd,
    current_user: UserPublic = Depends(get_current_user),
) -> CartOut:
    """Add quantity of a product to the cart."""
    return cart_service.add_cart_item(current_user.id, payload.product_id, payload.quantity)


@app.patch("/api/cart/items/{product_id}", response_model=CartOut, tags=["Cart"])
def update_cart_item(
    product_id: int,
    payload: CartItemUpdate,
    current_user: UserPublic = Depends(get_current_user),
) -> CartOut:
    """Set exact quantity of a cart line item (0 removes it)."""
    return cart_service.update_cart_item(current_user.id, product_id, payload.quantity)


@app.delete("/api/cart/items/{product_id}", response_model=CartOut, tags=["Cart"])
def remove_cart_item(
    product_id: int,
    current_user: UserPublic = Depends(get_current_user),
) -> CartOut:
    """Remove a product from the cart."""
    return cart_service.remove_cart_item(current_user.id, product_id)


@app.delete("/api/cart", response_model=CartOut, tags=["Cart"])
def clear_cart(current_user: UserPublic = Depends(get_current_user)) -> CartOut:
    """Clear all items and coupons from the cart."""
    return cart_service.clear_cart(current_user.id)


@app.post("/api/cart/coupon", response_model=CartOut, tags=["Cart"])
def apply_cart_coupon(
    payload: CartCouponApply,
    current_user: UserPublic = Depends(get_current_user),
) -> CartOut:
    """Validate and apply a coupon code to the cart."""
    return cart_service.apply_coupon_to_cart(current_user.id, payload.code)


@app.delete("/api/cart/coupon", response_model=CartOut, tags=["Cart"])
def remove_cart_coupon(current_user: UserPublic = Depends(get_current_user)) -> CartOut:
    """Remove any coupon currently applied to the cart."""
    return cart_service.remove_coupon_from_cart(current_user.id)


@app.post("/api/coupons/validate", response_model=CouponOut, tags=["Coupons"])
def validate_coupon(payload: CouponValidateRequest) -> CouponOut:
    """Validate a coupon code against a given subtotal."""
    return coupon_service.validate_coupon(payload.code, payload.subtotal)


@app.post("/api/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED, tags=["Checkout"])
def checkout(
    payload: CheckoutRequest,
    current_user: UserPublic = Depends(get_current_user),
) -> OrderOut:
    """Atomically deduct inventory, create an order, and clear the cart."""
    return checkout_service.process_checkout(current_user.id, payload)


@app.get("/api/orders", response_model=OrderListOut, tags=["Orders"])
def list_orders(current_user: UserPublic = Depends(get_current_user)) -> OrderListOut:
    """List orders for the authenticated user."""
    return checkout_service.list_orders(current_user.id)


@app.get("/api/orders/{order_id}", response_model=OrderOut, tags=["Orders"])
def get_order(
    order_id: int,
    current_user: UserPublic = Depends(get_current_user),
) -> OrderOut:
    """Retrieve details for a specific order owned by the authenticated user."""
    return checkout_service.get_order(current_user.id, order_id)


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve the storefront single-page frontend."""
    return FileResponse(FRONTEND_DIR / "index.html")


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
