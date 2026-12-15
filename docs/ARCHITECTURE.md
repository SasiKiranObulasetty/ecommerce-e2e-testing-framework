# Architecture & QA Test Specification — NovaCart E2E Testing Framework

## 1. System Architecture

This repository delivers two tightly integrated components:

1. **Target E-Commerce Store (`backend/` + `frontend/` + `data/`)**:
   - **FastAPI API & Static Host (`backend/app.py`)**: Serves REST endpoints under `/api/...`, system health at `/health`, and the responsive single-page storefront UI at `/`.
   - **Domain Service Layer (`backend/services/`)**:
     - `auth_service.py`: PBKDF2-HMAC-SHA256 password hashing with random 16-byte salts and stateless HMAC-SHA256 bearer tokens with `exp` enforcement.
     - `catalog_service.py`: Parameterized SQL search (`q`), category filter, price range validation (`min_price <= max_price`), `in_stock_only` filter, and safe allowlisted sorting.
     - `coupon_service.py`: Validates code existence, active status, UTC expiration, usage limits, and minimum subtotal requirements; computes capped percent or fixed discounts.
     - `cart_service.py`: Persistent SQLite carts enforcing out-of-stock guards, available stock limits, cumulative line limits (max 20 per line), automatic stale coupon clearing when subtotal drops below minimum, and deterministic pricing math (`compute_order_totals`).
     - `checkout_service.py`: Runs inside `BEGIN IMMEDIATE` SQLite transaction to conditionally decrement stock (`WHERE id = ? AND stock >= ?`), increment coupon `used_count`, snapshot immutable `orders` and `order_items`, and clear the cart atomically.
2. **Modular E2E Automation Framework (`framework/`)**:
   - `framework/client.py`: `StoreClient` wrapping `httpx.Client` / FastAPI `TestClient` with Page-Object domain facades (`auth`, `catalog`, `cart`, `checkout`), automatic Bearer token lifecycle, and per-call latency recording.
   - `framework/assertions.py`: Reusable domain assertions covering HTTP status/error diagnostics, catalog schema validation, cart subtotal/discount/shipping/tax math invariants, order-to-cart snapshot parity, and inventory decrement checks.
   - `framework/reporter.py`: Generates structured JSON (`e2e_report.json`) and standalone styled HTML (`e2e_report.html`) execution dashboards.

## 2. Database Schema (SQLite)

- `users`: `id`, `email` (unique), `full_name`, `password_hash`, `role`, `created_at`
- `products`: `id`, `sku` (unique), `name`, `category`, `description`, `price`, `stock`, `image_emoji`
- `coupons`: `code` (PK), `discount_type`, `discount_value`, `min_subtotal`, `max_discount`, `active`, `expires_at`, `usage_limit`, `used_count`
- `carts`: `user_id` (PK/FK), `coupon_code`, `updated_at`
- `cart_items`: `id`, `user_id`, `product_id`, `quantity` (unique `(user_id, product_id)`)
- `orders`: `id`, `order_number` (unique), `user_id`, `status`, `coupon_code`, `subtotal`, `discount_amount`, `shipping_amount`, `tax_amount`, `total_amount`, `shipping_name`, `shipping_address`, `payment_last4`, `created_at`
- `order_items`: `id`, `order_id`, `product_id`, `sku`, `product_name`, `unit_price`, `quantity`, `line_total`

## 3. Atomic Checkout & Pricing Invariants

```
discounted_subtotal = max(0.0, subtotal - discount_amount)
shipping_amount     = 0.00 if (subtotal == 0 or discounted_subtotal >= 75.00) else 7.99
tax_amount          = round(discounted_subtotal * 0.08, 2)
total_amount        = round(discounted_subtotal + shipping_amount + tax_amount, 2)
```

During checkout (`POST /api/checkout`):
1. Acquire `BEGIN IMMEDIATE` write lock in SQLite.
2. Verify cart is non-empty (`400` otherwise).
3. For each cart item, execute `UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?`. If `rowcount == 0`, roll back the entire transaction and return `400 Insufficient stock`.
4. Re-validate any attached coupon and atomically increment `used_count`.
5. Insert `orders` + `order_items`, clear `cart_items` + `carts.coupon_code`, and commit.

## 4. QA Test Coverage Matrix

| Domain | Positive Scenarios | Negative & Edge Scenarios |
|---|---|---|
| Auth (`test_auth_e2e.py`) | Register (201), case-insensitive login (200), `/me` profile | Duplicate email (409), bad credentials (401), missing/malformed/expired token (401), bad email/short password (422) |
| Catalog (`test_catalog_search_e2e.py`) | Health check, UI root, search, category, price bounds, stock filter, sorting | Missing product (404), `min_price > max_price` (422), invalid sort key (422) |
| Cart & Coupons (`test_cart_and_coupons_e2e.py`) | Add/update/remove/clear, free-shipping threshold, `SAVE10`/`FLAT20`/`VIP25` cap math, standalone validation | Out-of-stock (400), cumulative > stock (400), >20 line limit (400), expired/inactive/unknown/below-min coupon, auto-clear on item removal |
| Checkout & Orders (`test_checkout_and_orders_e2e.py`) | Full E2E purchase flow, atomic stock decrement, cart clear, order history & detail | Concurrent oversell guard (400), empty cart checkout (400), invalid card digits (422), cross-user order access (403), missing order (404) |
| Reporter (`test_framework_reporter.py`) | Summary math, JSON schema, HTML generation | HTML escaping of assertion tracebacks |
