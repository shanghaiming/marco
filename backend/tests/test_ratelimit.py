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
