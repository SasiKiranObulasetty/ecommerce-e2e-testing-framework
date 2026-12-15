"""Runtime configuration helpers for the E-Commerce Store backend."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "store.db"
SEED_DATA_PATH = BASE_DIR / "data" / "seed_catalog.json"
FRONTEND_DIR = BASE_DIR / "frontend"

TAX_RATE = 0.08
FREE_SHIPPING_THRESHOLD = 75.00
FLAT_SHIPPING_FEE = 7.99
MAX_LINE_QUANTITY = 20


def get_db_path() -> Path:
    """Return the configured SQLite database file path."""
    raw = os.environ.get("ECOMMERCE_DB_PATH")
    return Path(raw) if raw else DEFAULT_DB_PATH


def get_secret_key() -> str:
    """Return the HMAC signing secret for session bearer tokens."""
    return os.environ.get("ECOMMERCE_SECRET_KEY", "dev-local-ecommerce-hmac-secret-change-in-prod")


def get_token_ttl_seconds() -> int:
    """Return token lifetime in seconds."""
    return int(os.environ.get("ECOMMERCE_TOKEN_TTL_SECONDS", "86400"))
