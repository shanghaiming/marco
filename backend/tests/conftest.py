"""Pytest fixtures shared across tests."""
import os

# Set test env before app import
os.environ.setdefault("DATABASE_URL", "sqlite:///test.db")
os.environ.setdefault("JWT_SECRET", "test-secret-32-bytes-aaaaaaaaaaaaa")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-pass")
os.environ.setdefault("FRED_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

import pytest


@pytest.fixture(autouse=True)
def _reset_db_engine():
    """Reset DB engine singletons between tests for isolation."""
    try:
        import app.db

        app.db._engine = None
        app.db._session_factory = None
    except ImportError:
        pass
    yield
    try:
        import app.db

        app.db._engine = None
        app.db._session_factory = None
    except ImportError:
        pass


@pytest.fixture
def app_config():
    """Application config for tests."""
    from app.config import get_settings

    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    return get_settings()
