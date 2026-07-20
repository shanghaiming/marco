"""Tests for app.db Redis client singleton + reset semantics."""
from __future__ import annotations

import pytest

from app import db


@pytest.fixture(autouse=True)
def _reset_redis_state():
    db._redis_client = None
    db._redis_unavailable = False
    yield
    db._redis_client = None
    db._redis_unavailable = False


def test_get_redis_client_returns_none_when_unreachable(monkeypatch):
    """If redis.from_url().ping() raises, get_redis_client returns None."""

    class _RaisingClient:
        def __init__(self, *a, **kw):
            pass

        def ping(self):
            raise OSError("connection refused")

    class FakeRedisModule:
        @staticmethod
        def from_url(*a, **kw):
            return _RaisingClient()

    monkeypatch.setitem(__import__("sys").modules, "redis", FakeRedisModule)
    result = db.get_redis_client()
    assert result is None
    # Cached as unavailable so subsequent calls skip the import
    assert db._redis_unavailable is True
    # Second call still returns None without trying again
    assert db.get_redis_client() is None


def test_get_redis_client_caches_successful_connection(monkeypatch):
    class _OKClient:
        pinged = 0

        def ping(self):
            type(self).pinged += 1

    class FakeRedisModule:
        @staticmethod
        def from_url(*a, **kw):
            return _OKClient()

    monkeypatch.setitem(__import__("sys").modules, "redis", FakeRedisModule)
    db._redis_client = None
    db._redis_unavailable = False
    first = db.get_redis_client()
    assert first is not None
    second = db.get_redis_client()
    assert second is first  # cached


def test_reset_engine_cache_clears_redis_state():
    db._redis_client = "sentinel"
    db._redis_unavailable = True
    db.reset_engine_cache()
    assert db._redis_client is None
    assert db._redis_unavailable is False
