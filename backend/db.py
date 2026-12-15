"""SQLite database schema, connection management, and idempotent seeding."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from backend.config import SEED_DATA_PATH, get_db_path

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'customer',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    price REAL NOT NULL CHECK (price >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0),
    image_emoji TEXT NOT NULL DEFAULT '📦'
);

CREATE TABLE IF NOT EXISTS coupons (
    code TEXT PRIMARY KEY,
    discount_type TEXT NOT NULL CHECK (discount_type IN ('percent', 'fixed')),
    discount_value REAL NOT NULL CHECK (discount_value > 0),
    min_subtotal REAL NOT NULL DEFAULT 0 CHECK (min_subtotal >= 0),
    max_discount REAL,
    active INTEGER NOT NULL DEFAULT 1,
    expires_at TEXT NOT NULL,
    usage_limit INTEGER NOT NULL DEFAULT 1000,
    used_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS carts (
    user_id INTEGER PRIMARY KEY,
    coupon_code TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (coupon_code) REFERENCES coupons (code) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS cart_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    UNIQUE (user_id, product_id),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed',
    coupon_code TEXT,
    subtotal REAL NOT NULL,
    discount_amount REAL NOT NULL,
    shipping_amount REAL NOT NULL,
    tax_amount REAL NOT NULL,
    total_amount REAL NOT NULL,
    shipping_name TEXT NOT NULL,
    shipping_address TEXT NOT NULL,
    payment_last4 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    sku TEXT NOT NULL,
    product_name TEXT NOT NULL,
    unit_price REAL NOT NULL,
    quantity INTEGER NOT NULL,
    line_total REAL NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
);
"""


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    """Open a configured SQLite connection."""
    target = db_path or get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager yielding an open SQLite connection and closing it cleanly."""
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: Path | None = None, seed_path: Path = SEED_DATA_PATH) -> None:
    """Initialize tables and seed default products/coupons idempotently."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        product_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if product_count == 0 and seed_path.exists():
            seed_data = json.loads(seed_path.read_text(encoding="utf-8"))
            for item in seed_data.get("products", []):
                conn.execute(
                    """
                    INSERT INTO products (sku, name, category, description, price, stock, image_emoji)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["sku"],
                        item["name"],
                        item["category"],
                        item["description"],
                        float(item["price"]),
                        int(item["stock"]),
                        item.get("image_emoji", "📦"),
                    ),
                )
            for coupon in seed_data.get("coupons", []):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO coupons (
                        code, discount_type, discount_value, min_subtotal,
                        max_discount, active, expires_at, usage_limit, used_count
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        coupon["code"].upper(),
                        coupon["discount_type"],
                        float(coupon["discount_value"]),
                        float(coupon["min_subtotal"]),
                        float(coupon["max_discount"]) if coupon["max_discount"] is not None else None,
                        int(coupon["active"]),
                        coupon["expires_at"],
                        int(coupon["usage_limit"]),
                    ),
                )
        conn.commit()
