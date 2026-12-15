# NovaCart — E-Commerce End-to-End Testing Framework

A full-stack QA & SDET portfolio project pairing **(1) a complete target E-Commerce Store application** (FastAPI + SQLite + responsive vanilla JS storefront) with **(2) a modular E2E/API Automation Framework** featuring Page-Object API facades, reusable domain assertions, atomic concurrency tests, and automated JSON/HTML execution reporting.

---

## Overview & Problem

Online stores routinely break silently in high-risk customer journeys:
- **Authentication & session boundaries**: leaked/expired tokens or cross-user order access.
- **Catalog search & filtering**: broken price bounds, sorting mismatches, or unvalidated query parameters.
- **Cart state & limits**: allowing out-of-stock adds, exceeding per-line caps, or failing to recalculate shipping thresholds when items are updated.
- **Coupon math**: expired/inactive codes slipping through, missing minimum-subtotal enforcement, or stale discounts persisting after cart edits.
- **Checkout & inventory integrity**: race conditions causing negative stock or partial commits when two buyers check out concurrently.

This project solves that by delivering both a realistic, stateful store target and a clean, reusable automation framework that verifies positive flows, negative edge cases, financial math invariants, and atomic stock deduction on every test run.

## Motivation & Objectives

1. **Realistic Test Target**: Replace brittle toy mocks with a real FastAPI + SQLite transactional backend and interactive web UI (`/`).
2. **Page-Object API Abstraction**: Encapsulate HTTP calls, Bearer token management, and latency tracking inside `framework/client.py` (`StoreClient` with `.auth`, `.catalog`, `.cart`, `.checkout`).
3. **Invariant-Driven Assertions**: Centralize financial math, discount caps, order-to-cart parity, and stock-decrement checks in `framework/assertions.py`.
4. **Actionable Reporting**: Automatically emit structured JSON and styled HTML QA execution reports (`reports/e2e_report.json` & `reports/e2e_report.html`) after every `pytest` run.

## Key Features

### Target Store (`backend/` + `frontend/` + `data/`)
- **Customer Auth**: PBKDF2-HMAC-SHA256 password hashing + HMAC-SHA256 signed bearer tokens with TTL expiration (`/api/auth/register`, `/api/auth/login`, `/api/auth/me`).
- **Catalog Search & Filtering**: Keyword search (`q`), category filter, `min_price`/`max_price` validation, `in_stock_only`, and allowlisted sorting (`/api/products`, `/api/categories`).
- **Cart & Pricing Engine**: Persistent SQLite carts with stock checks, max-20 line quantity cap, \$75 free-shipping threshold (\$7.99 flat below), 8% estimated tax, and automatic stale-coupon clearing.
- **Coupon Validation**: Seeded rules for percentage (`SAVE10`, `VIP25` with \$75 cap), fixed (`FLAT20`), expired (`EXPIRED50`), and inactive (`INACTIVE15`) codes.
- **Atomic Checkout & Order History**: SQLite `BEGIN IMMEDIATE` transaction deducting stock conditionally (`WHERE id = ? AND stock >= ?`), recording immutable order snapshots, clearing the cart, and enforcing order ownership (`403` on cross-user access).
- **Interactive Web UI**: Dark-slate storefront at `/` wired to every backend endpoint.

### E2E Automation Framework (`framework/` + `tests/`)
- **`StoreClient` & Domain Pages**: Clean `auth`, `catalog`, `cart`, and `checkout` domain objects capturing `ApiResponse` status, JSON payload, and latency (`elapsed_ms`).
- **Reusable Assertions**: `assert_cart_math`, `assert_discount_math`, `assert_order_matches_cart`, `assert_stock_decremented`, `assert_error_response`, and `assert_product_catalog_valid`.
- **JSON & HTML Test Reporter**: Generates summary metrics (total, passed, failed, pass rate, duration) and per-scenario diagnostics.
- **18 Isolated E2E & Unit Scenarios**: Covers auth security, catalog search, cart limits, coupon math, concurrent stock contention, cross-user order isolation, and report generation.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend API | FastAPI, Pydantic v2, Uvicorn |
| Database | SQLite (parameterized SQL + `BEGIN IMMEDIATE` transactions) |
| Frontend UI | HTML5, CSS3, Vanilla JavaScript (`fetch`) |
| Automation Framework | Python 3, `httpx` / FastAPI `TestClient`, custom assertions & HTML/JSON reporter |
| Test Runner | `pytest` |
| Deployment Configs | Docker, Docker Compose, Render Blueprint |

## Architecture

```mermaid
flowchart LR
    UI["Storefront Web UI (frontend/)"] -->|REST + Bearer Token| API["FastAPI App (backend/app.py)"]
    E2E["Pytest + StoreClient (framework/)"] -->|TestClient / httpx| API

    API --> AUTH["auth_service (PBKDF2 + HMAC)"]
    API --> CAT["catalog_service (Search & Filters)"]
    API --> CART["cart_service (Limits & Pricing Math)"]
    API --> COUP["coupon_service (Rules & Caps)"]
    API --> CHK["checkout_service (Atomic Stock & Orders)"]

    AUTH & CAT & CART & COUP & CHK --> DB[("SQLite Database")]
    E2E --> REP["Reporter (e2e_report.json / .html)"]
```

## Directory Structure

```text
Ecommerce_E2E_Testing_Framework/
├── backend/
│   ├── __init__.py
│   ├── app.py                  # FastAPI app, lifespan, /health, /api/* routes, static UI
│   ├── config.py               # Environment & pricing configuration
│   ├── db.py                   # SQLite schema, connection context, idempotent seeding
│   ├── models.py               # Pydantic v2 request/response schemas
│   └── services/
│       ├── __init__.py
│       ├── auth_service.py     # Registration, login, PBKDF2, HMAC token signing
│       ├── cart_service.py     # Cart CRUD, limits, totals math, coupon auto-invalidation
│       ├── catalog_service.py  # Search, filters, sorting, product lookup
│       ├── checkout_service.py # Atomic stock deduction, order snapshots, ownership checks
│       └── coupon_service.py   # Coupon validation & percent/fixed discount math
├── data/
│   └── seed_catalog.json       # 12 realistic products + 5 test coupons (zero PII)
├── deploy/
│   ├── .env.example
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── render.yaml
├── docs/
│   └── ARCHITECTURE.md         # System design, DB schema, pricing formulas, QA matrix
├── framework/
│   ├── __init__.py
│   ├── assertions.py           # Domain-level E2E assertions
│   ├── client.py               # StoreClient & Page-Object API wrappers
│   └── reporter.py             # JSON & styled HTML test execution report generator
├── frontend/
│   ├── app.js                  # Interactive storefront client wired to /api/*
│   ├── index.html              # Storefront markup & modals
│   └── styles.css              # Responsive dark-slate styling
├── tests/
│   ├── conftest.py             # Isolated tmp_path SQLite DB + automatic report hook
│   ├── test_auth_e2e.py
│   ├── test_cart_and_coupons_e2e.py
│   ├── test_catalog_search_e2e.py
│   ├── test_checkout_and_orders_e2e.py
│   └── test_framework_reporter.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Prerequisites & Setup

- Python 3.11+
- Virtual environment with dependencies installed:

```bash
python -m venv .venv
# Activate your virtual environment, then install dependencies:
pip install -r requirements.txt
```

## Environment Variables

See `deploy/.env.example`:

| Variable | Default | Description |
|---|---|---|
| `ECOMMERCE_DB_PATH` | `./data/store.db` | Path to the SQLite database file |
| `ECOMMERCE_SECRET_KEY` | `dev-local-ecommerce-hmac-secret-change-in-prod` | HMAC-SHA256 signing secret for bearer tokens |
| `ECOMMERCE_TOKEN_TTL_SECONDS` | `86400` | Bearer token lifetime in seconds |

## Verified Run & Test Commands

### Run the Storefront App Locally

```bash
uvicorn backend.app:app --reload --port 8000
```

Then open `http://127.0.0.1:8000` in your browser (or `http://127.0.0.1:8000/docs` for OpenAPI Swagger UI).

### Run the Full E2E Test Suite & Generate Reports

```bash
python -m pytest tests -v
```

**Verified Test Result:** `18 passed, 0 failed` across `tests/test_auth_e2e.py`, `tests/test_catalog_search_e2e.py`, `tests/test_cart_and_coupons_e2e.py`, `tests/test_checkout_and_orders_e2e.py`, and `tests/test_framework_reporter.py`.

Running `pytest` automatically generates:
- `reports/e2e_report.json`
- `reports/e2e_report.html`

## Deployment (`deploy/`)

Ready-to-use deployment artifacts are provided in `deploy/`:
- `deploy/Dockerfile` & `deploy/docker-compose.yml` for containerized hosting (note: container image builds were not executed locally because a Docker daemon is not installed on the local Windows host).
- `deploy/render.yaml` for Render Python web service deployment with `/health` check.

## Limitations

- **Storage Engine**: Uses local SQLite; suitable for single-instance deployments and deterministic QA isolation, while high-throughput multi-replica production clusters would swap in PostgreSQL.
- **Browser Automation**: E2E tests exercise the complete REST API contract and static `/` serving through `StoreClient` + FastAPI `TestClient`; headless browser DOM click-through tests (e.g., Playwright) are not included in this repository.
- **Payments**: Checkout validates card last-4 formatting (`^\d{4}$`) without calling an external payment gateway.
