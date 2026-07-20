"""Tests for the per-IP rate limiter (in-memory path).

Redis path is exercised via _check_redis separately. We focus on:
- parse_limit accepts standard specs and rejects bad ones
- in-memory sliding window allows N then blocks
- _is_disabled short-circuits when RATELIMIT_DISABLED is set
"""
from __future__ import annotations

import os
import time

import pytest

from app.core import ratelimit
from app.db import reset_engine_cache


def test_parse_limit_accepts_standard_specs():
    assert ratelimit.parse_limit("10/minute") == (10, 60)
    assert ratelimit.parse_limit("1/second") == (1, 1)
    assert ratelimit.parse_limit("100/hour") == (100, 3600)
    assert ratelimit.parse_limit("5/day") == (5, 86400)
    # whitespace and case insensitivity
    assert ratelimit.parse_limit("  10 / MINUTE  ") == (10, 60)


def test_parse_limit_rejects_bad_specs():
    for bad in ["", "abc", "10", "10/", "10/year", "-5/minute"]:
        with pytest.raises(ValueError):
            ratelimit.parse_limit(bad)


def test_in_memory_allows_up_to_limit_then_blocks():
    ratelimit._LOGIN_BUCKETS.clear()
    now = 1_000_000.0
    key = "test:allow"
    for i in range(5):
        assert ratelimit._check_in_memory(key, count=5, window=60, now=now + i) is True
    # 6th should fail
    assert ratelimit._check_in_memory(key, count=5, window=60, now=now + 10) is False


def test_in_memory_sliding_window_evicts_expired():
    ratelimit._LOGIN_BUCKETS.clear()
    now = 1_000_000.0
    key = "test:slide"
    # Fill bucket at t0
    for i in range(3):
        ratelimit._check_in_memory(key, count=3, window=60, now=now + i)
    # Past the window — old entries pruned, request allowed
    assert ratelimit._check_in_memory(key, count=3, window=60, now=now + 100) is True


def test_is_disabled_honors_env(monkeypatch):
    monkeypatch.setenv("RATELIMIT_DISABLED", "1")
    assert ratelimit._is_disabled() is True
    monkeypatch.setenv("RATELIMIT_DISABLED", "0")
    assert ratelimit._is_disabled() is False
    monkeypatch.delenv("RATELIMIT_DISABLED", raising=False)
    assert ratelimit._is_disabled() is False


def test_client_ip_ignores_xff_from_untrusted_peer(monkeypatch):
    """X-Forwarded-For from an untrusted direct peer must NOT be honored."""
    from app.api import deps  # noqa: F401  -- ensure app.config importable
    from app.config import reset_settings_cache

    reset_settings_cache()
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1,::1")

    class FakeReq:
        class _U:
            path = "/x"

        url = _U()
        headers = {"x-forwarded-for": "9.9.9.9"}
        client = type("C", (), {"host": "203.0.113.7"})()

    # Direct peer is 203.0.113.7 — not in trusted_proxies → ignore XFF.
    assert ratelimit._client_ip(FakeReq()) == "203.0.113.7"


def test_client_ip_honors_xff_from_trusted_peer(monkeypatch):
    """When the direct peer is a trusted proxy, XFF is honored."""
    from app.config import reset_settings_cache

    reset_settings_cache()
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1,::1")

    class FakeReq:
        class _U:
            path = "/x"

        url = _U()
        headers = {"x-forwarded-for": "9.9.9.9, 10.0.0.1"}
        client = type("C", (), {"host": "127.0.0.1"})()

    # Direct peer is 127.0.0.1 — trusted → leftmost XFF entry is used.
    assert ratelimit._client_ip(FakeReq()) == "9.9.9.9"


def test_client_ip_no_xff_returns_direct_host(monkeypatch):
    from app.config import reset_settings_cache

    reset_settings_cache()
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1")

    class FakeReq:
        class _U:
            path = "/x"

        url = _U()
        headers: dict[str, str] = {}
        client = type("C", (), {"host": "198.51.100.20"})()

    assert ratelimit._client_ip(FakeReq()) == "198.51.100.20"


def test_make_limiter_dep_noop_when_disabled(monkeypatch):
    monkeypatch.setenv("RATELIMIT_DISABLED", "1")
    ratelimit._LOGIN_BUCKETS.clear()
    dep = ratelimit.make_limiter("1/minute")

    class FakeRequest:
        class _U:
            path = "/api/auth/login"

        url = _U()
        headers: dict[str, str] = {}
        client = type("C", (), {"host": "127.0.0.1"})()

    # Should not raise even though limit is 1/minute and we call many times
    for _ in range(20):
        dep(FakeRequest())


class _FakePipe:
    """Minimal subset of redis-py pipeline used by _check_redis.

    Backs onto a dict-of-dicts: outer key is the redis key, inner dict
    is member -> score. This matches ZSET semantics: zadd with the same
    member updates the score rather than adding a duplicate.
    """

    def __init__(self, store):
        self._store = store
        self._ops: list[tuple] = []

    def zremrangebyscore(self, key, low, high):
        self._ops.append(("zremrangebyscore", key, low, high))

    def zcard(self, key):
        self._ops.append(("zcard", key))

    def zadd(self, key, mapping):
        self._ops.append(("zadd", key, mapping))

    def expire(self, key, ttl):
        self._ops.append(("expire", key, ttl))

    def execute(self):
        results: list = []
        for op in self._ops:
            kind = op[0]
            if kind == "zremrangebyscore":
                _, key, low, high = op
                zset = self._store.setdefault(key, {})
                # Drop members whose score is in [low, high]
                for m in [k for k, v in zset.items() if low <= v <= high]:
                    del zset[m]
                results.append(0)
            elif kind == "zcard":
                _, key = op
                results.append(len(self._store.get(key, {})))
            elif kind == "zadd":
                _, key, mapping = op
                zset = self._store.setdefault(key, {})
                added = 0
                for member, score in mapping.items():
                    if member not in zset:
                        added += 1
                    zset[member] = score
                results.append(added)
            elif kind == "expire":
                results.append(True)
        self._ops.clear()
        return results


class _FakeRedis:
    """In-memory Redis stand-in for unit tests of the Redis path."""

    def __init__(self):
        # outer: key -> {member: score}
        self.store: dict[str, dict[str, float]] = {}

    def pipeline(self):
        return _FakePipe(self.store)

    def zrem(self, key, member):
        zset = self.store.get(key, {})
        if member in zset:
            del zset[member]
            return 1
        return 0


@pytest.fixture
def fake_redis(monkeypatch):
    fake = _FakeRedis()

    def _fake_get_redis_client():
        return fake

    monkeypatch.setattr(ratelimit, "_redis", _fake_get_redis_client)
    return fake


def test_check_redis_allows_under_limit(fake_redis):
    fake_redis.store.clear()
    now = 1_000_000.0
    for i in range(3):
        assert ratelimit._check_redis("k", count=5, window=60, now=now + i) is True
    # 4th still under limit
    assert ratelimit._check_redis("k", count=5, window=60, now=now + 10) is True


def test_check_redis_blocks_at_limit(fake_redis):
    fake_redis.store.clear()
    now = 1_000_000.0
    # 5 distinct `now` values → 5 distinct members, all under limit
    for i in range(5):
        assert ratelimit._check_redis("k", count=5, window=60, now=now + i) is True
    # 6th within the window should be blocked (now+10 < 60s window)
    assert ratelimit._check_redis("k", count=5, window=60, now=now + 10) is False
    # And the rejected request must not have been added to the set
    assert len(fake_redis.store["k"]) == 5


def test_check_redis_blocks_after_limit_and_undoes_add(fake_redis):
    """Critical invariant: when over-limit, the speculative zadd is undone."""
    fake_redis.store.clear()
    now = 1_000_000.0
    for i in range(3):
        ratelimit._check_redis("k", count=3, window=60, now=now + i)
    pre = len(fake_redis.store["k"])
    assert pre == 3
    # Over-limit call within the window must not increase the set size
    assert ratelimit._check_redis("k", count=3, window=60, now=now + 10) is False
    assert len(fake_redis.store["k"]) == 3


def test_check_redis_prunes_expired_entries(fake_redis):
    """zremrangebyscore should evict members older than the window."""
    fake_redis.store.clear()
    base = 1_000_000.0
    # Add 3 entries at base
    for i in range(3):
        ratelimit._check_redis("k", count=10, window=60, now=base + i)
    # Advance well past the window — old entries should be pruned by
    # zremrangebyscore inside _check_redis, leaving room for a new add.
    result = ratelimit._check_redis("k", count=3, window=60, now=base + 1000)
    assert result is True
    # Only the fresh entry should remain
    assert len(fake_redis.store["k"]) == 1
