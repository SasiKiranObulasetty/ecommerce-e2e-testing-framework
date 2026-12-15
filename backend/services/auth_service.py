"""Authentication, password hashing, and HMAC bearer token services."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone

from fastapi import HTTPException, status

from backend.config import get_secret_key, get_token_ttl_seconds
from backend.db import get_connection
from backend.models import AuthResponse, LoginRequest, RegisterRequest, UserPublic


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def hash_password(password: str) -> str:
    """Hash a password with a per-user random salt using PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored salt:digest string."""
    try:
        salt_hex, digest_hex = stored_hash.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(candidate, expected)


def create_access_token(user_id: int, email: str, role: str) -> tuple[str, int]:
    """Create a signed HMAC-SHA256 bearer token and return (token, ttl_seconds)."""
    now = int(time.time())
    ttl = get_token_ttl_seconds()
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + ttl,
        "jti": secrets.token_hex(8),
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(
        get_secret_key().encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64url_encode(signature)}", ttl


def decode_access_token(token: str) -> dict:
    """Verify signature and expiration of a bearer token."""
    try:
        payload_b64, sig_b64 = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token",
        ) from exc

    expected_sig = hmac.new(
        get_secret_key().encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token encoding",
        ) from exc

    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token signature",
        )

    if int(payload.get("exp", 0)) <= int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired",
        )
    return payload


def _row_to_user(row) -> UserPublic:
    return UserPublic(
        id=int(row["id"]),
        email=row["email"],
        full_name=row["full_name"],
        role=row["role"],
        created_at=row["created_at"],
    )


def register_user(payload: RegisterRequest) -> AuthResponse:
    """Register a new customer account and issue an access token."""
    now_iso = datetime.now(timezone.utc).isoformat()
    pw_hash = hash_password(payload.password)

    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists",
            )

        cursor = conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, created_at)
            VALUES (?, ?, ?, 'customer', ?)
            """,
            (payload.email, payload.full_name, pw_hash, now_iso),
        )
        user_id = int(cursor.lastrowid)
        conn.execute(
            "INSERT INTO carts (user_id, coupon_code, updated_at) VALUES (?, NULL, ?)",
            (user_id, now_iso),
        )
        conn.commit()

        row = conn.execute(
            "SELECT id, email, full_name, role, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    user = _row_to_user(row)
    token, ttl = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, expires_in=ttl, user=user)


def login_user(payload: LoginRequest) -> AuthResponse:
    """Authenticate an existing user and issue an access token."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, email, full_name, password_hash, role, created_at FROM users WHERE email = ?",
            (payload.email,),
        ).fetchone()

    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    user = _row_to_user(row)
    token, ttl = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, expires_in=ttl, user=user)


def get_user_by_id(user_id: int) -> UserPublic:
    """Fetch a user record by ID or raise 401 if missing."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, email, full_name, role, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists",
        )
    return _row_to_user(row)
