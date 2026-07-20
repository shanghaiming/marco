"""Tests for password hashing and JWT."""
from datetime import timedelta

from app.core.auth import create_access_token, decode_access_token
from app.core.security import hash_password, verify_password


def test_hash_and_verify_password():
    raw = "my-secret-pw"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(raw, hashed) is True
    assert verify_password("wrong", hashed) is False


def test_create_and_decode_jwt():
    token = create_access_token({"sub": "admin"}, expires_delta=timedelta(minutes=5))
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "admin"
    assert "exp" in payload


def test_decode_invalid_jwt_returns_none():
    payload = decode_access_token("invalid.token.here")
    assert payload is None


def test_expired_jwt_returns_none():
    token = create_access_token({"sub": "admin"}, expires_delta=timedelta(seconds=-1))
    payload = decode_access_token(token)
    assert payload is None
