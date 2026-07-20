"""Tests for Settings."""
from app.config import Settings, reset_settings_cache


def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    monkeypatch.setenv("ADMIN_USERNAME", "adminuser")
    monkeypatch.setenv("ADMIN_PASSWORD", "adminpass")
    monkeypatch.setenv("FRED_API_KEY", "fredkey")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")
    reset_settings_cache()

    s = Settings()

    assert s.database_url == "postgresql://u:p@h/db"
    assert s.jwt_secret == "a" * 32
    assert s.admin_username == "adminuser"
    assert s.admin_password == "adminpass"
    assert s.fred_api_key == "fredkey"
    assert s.redis_url == "redis://r:6379/0"
    assert s.default_history_years == 10


def test_fred_api_key_optional(monkeypatch):
    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.setenv("JWT_SECRET", "a" * 32)
    monkeypatch.setenv("ADMIN_USERNAME", "adminuser")
    monkeypatch.setenv("ADMIN_PASSWORD", "adminpass")
    monkeypatch.setenv("REDIS_URL", "redis://r:6379/0")
    reset_settings_cache()

    s = Settings()
    assert s.fred_api_key == ""
