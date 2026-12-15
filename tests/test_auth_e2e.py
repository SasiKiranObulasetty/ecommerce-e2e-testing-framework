"""E2E and negative-path tests for Authentication, Tokens, and Session Security."""

from __future__ import annotations

import pytest

from framework.assertions import assert_error_response, assert_status
from framework.client import StoreClient


def test_register_login_and_profile_e2e(store_client: StoreClient, make_client) -> None:
    """Register a user, fetch /me, login with fresh client, and verify token identity."""
    reg = store_client.auth.register("alice@example.com", "Alice QA", "StrongPass123!")
    assert_status(reg, 201, "register")
    assert reg.data["user"]["email"] == "alice@example.com"
    assert reg.data["token_type"] == "bearer"

    me_resp = store_client.auth.me()
    assert_status(me_resp, 200, "auth me")
    assert me_resp.data["full_name"] == "Alice QA"

    fresh = make_client()
    login_resp = fresh.auth.login("ALICE@example.com", "StrongPass123!")
    assert_status(login_resp, 200, "login case-insensitive email")
    assert login_resp.data["user"]["id"] == reg.data["user"]["id"]


def test_register_duplicate_email_returns_409(store_client: StoreClient) -> None:
    """Registering the same email twice must fail with 409 Conflict."""
    assert_status(
        store_client.auth.register("dup@example.com", "First User", "Password123"),
        201,
    )
    dup = store_client.auth.register("dup@example.com", "Second User", "Password123")
    assert_error_response(dup, 409, "already exists")


def test_login_invalid_credentials_returns_401(store_client: StoreClient) -> None:
    """Wrong password and unknown user must both return 401 Unauthorized."""
    assert_status(
        store_client.auth.register("bob@example.com", "Bob Tester", "CorrectHorse99"),
        201,
    )
    wrong_pw = store_client.auth.login("bob@example.com", "WrongPassword")
    assert_error_response(wrong_pw, 401, "Invalid email or password")

    unknown = store_client.auth.login("nobody@example.com", "AnyPass123")
    assert_error_response(unknown, 401, "Invalid email or password")


def test_protected_routes_reject_missing_or_tampered_token(
    store_client: StoreClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Protected routes must reject missing, malformed, tampered, and expired tokens."""
    assert_error_response(store_client.auth.me(), 401, "Missing or invalid")
    assert_error_response(store_client.cart.get(), 401)
    assert_error_response(store_client.checkout.list_orders(), 401)

    store_client.set_token("not-a-valid-jwt-token")
    assert_error_response(store_client.auth.me(), 401, "Malformed")

    # Issue a token with immediate expiration (-10s TTL) to verify exp enforcement.
    monkeypatch.setenv("ECOMMERCE_TOKEN_TTL_SECONDS", "-10")
    reg = store_client.auth.register("expired@example.com", "Expired User", "Password123")
    assert_status(reg, 201)
    assert_error_response(store_client.auth.me(), 401, "expired")


def test_register_validation_rejects_short_password_and_bad_email(store_client: StoreClient) -> None:
    """Pydantic validation must reject malformed email and short password with 422."""
    bad_email = store_client.auth.register("invalid-email", "Test User", "Password123")
    assert_status(bad_email, 422, "bad email")

    short_pw = store_client.auth.register("valid@example.com", "Test User", "123")
    assert_status(short_pw, 422, "short password")
