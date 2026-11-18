"""Pytest fixtures shared across tests."""
import os

# Set test env before app import
os.environ.setdefault("DATABASE_URL", "sqlite:///test.db")
os.environ.setdefault("JWT_SECRET", "test-secret-32-bytes-aaaaaaaaaaaaa")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-pass")
os.environ.setdefault("FRED_API_KEY", "test-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
# Bypass login rate limiting in tests so the suite can call /auth/login freely.
os.environ.setdefault("RATELIMIT_DISABLED", "1")

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--live",
        action="store_true",
        default=False,
        help="Run tests marked `live` (hit real external APIs).",
    )


def pytest_collection_modifyitems(config, items):
    """Skip `live` tests unless --live is passed (see pyproject markers)."""
    if config.getoption("--live"):
        return
    skip_live = pytest.mark.skip(reason="live test, run with --live to enable")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture(autouse=True)
def _hermetic_network_env(monkeypatch):
    """Strip ambient proxy env so tests never depend on the host's proxy setup.

    A local socks:// ALL_PROXY (e.g. Clash) makes plain httpx client
    construction raise before any test transport mock is even installed.
    """
    for var in (
        "ALL_PROXY", "all_proxy",
        "HTTP_PROXY", "http_proxy",
        "HTTPS_PROXY", "https_proxy",
        "NO_PROXY", "no_proxy",
    ):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture(autouse=True)
def _reset_db_engine():
    """Reset DB engine singletons + rate-limiter buckets between tests."""
    try:
        import app.db

        app.db._engine = None
        app.db._session_factory = None
    except ImportError:
        pass
    try:
        from app.core import ratelimit

        ratelimit._LOGIN_BUCKETS.clear()
    except ImportError:
        pass
    yield
    try:
        import app.db

        app.db._engine = None
        app.db._session_factory = None
    except ImportError:
        pass
    try:
        from app.core import ratelimit

        ratelimit._LOGIN_BUCKETS.clear()
    except ImportError:
        pass


@pytest.fixture
def app_config():
    """Application config for tests."""
    from app.config import get_settings

    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    return get_settings()
