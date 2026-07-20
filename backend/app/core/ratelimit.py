"""Per-IP login rate limiter.

Sliding-window counter backed by Redis when reachable, falling back to
an in-memory dict for tests / single-instance dev runs. Limits are
expressed as `N/period`, e.g. `10/minute`.
"""
from __future__ import annotations

import os
import re
import time
from collections import defaultdict
from collections.abc import Callable
from threading import Lock

from fastapi import HTTPException, Request, status

_LOGIN_BUCKETS: dict[tuple[str, str], list[float]] = defaultdict(list)
_LOCK = Lock()

try:  # optional dep
    from redis.exceptions import RedisError  # type: ignore[import-untyped]
except Exception:  # pragma: no cover - redis may be absent in unit tests
    class RedisError(Exception):
        """Fallback when redis is not installed."""


_LIMIT_RE = re.compile(r"^\s*(\d+)\s*/\s*(minute|second|hour|day)\s*$", re.IGNORECASE)

_TO_SECONDS: dict[str, int] = {
    "second": 1,
    "minute": 60,
    "hour": 3600,
    "day": 86400,
}


def _is_disabled() -> bool:
    """Bypass switch for tests. Reads RATELIMIT_DISABLED env once per call."""
    return os.environ.get("RATELIMIT_DISABLED", "").lower() in {"1", "true", "yes"}


def parse_limit(spec: str) -> tuple[int, int]:
    """Return (count, window_seconds). Raises ValueError on bad spec."""
    m = _LIMIT_RE.match(spec)
    if not m:
        raise ValueError(f"Invalid rate limit spec: {spec!r}")
    count = int(m.group(1))
    return count, _TO_SECONDS[m.group(2).lower()]


def _client_ip(request: Request) -> str:
    """Return the originating client IP.

    Only honors X-Forwarded-For when the immediate peer is a trusted
    proxy (configured via Settings.trusted_proxies). This prevents
    arbitrary clients from spoofing their IP to bypass per-IP limits.
    """
    client_host = request.client.host if request.client else "unknown"
    try:
        from app.config import get_settings

        trusted = get_settings().trusted_proxies_list
    except Exception:
        trusted = frozenset()
    if client_host in trusted:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            # left-most entry is the original client (per RFC 7239)
            return forwarded.split(",")[0].strip()
    return client_host


def _redis():
    """Return a Redis client if configured and reachable, else None."""
    try:
        from app.db import get_redis_client  # local import to avoid cycles

        return get_redis_client()
    except Exception:
        return None


def _check_in_memory(key: str, count: int, window: int, now: float) -> bool:
    """Return True if request is allowed under sliding window."""
    with _LOCK:
        bucket = _LOGIN_BUCKETS[(key, str(window))]
        cutoff = now - window
        # drop stale entries
        bucket[:] = [t for t in bucket if t > cutoff]
        if len(bucket) >= count:
            return False
        bucket.append(now)
        return True


def _check_redis(key: str, count: int, window: int, now: float) -> bool | None:
    """Try Redis-backed sliding window. Return None if Redis unavailable."""
    r = _redis()
    if r is None:
        return None
    try:
        member = f"{now}:{id(key)}"
        # ZSET-based sliding window
        pipe = r.pipeline()
        pipe.zremrangebyscore(key, 0, now - window)
        pipe.zcard(key)
        pipe.zadd(key, {member: now})
        pipe.expire(key, window + 1)
        _, card, _, _ = pipe.execute()
        allowed = card < count
        if not allowed:
            # undo the add we just made
            r.zrem(key, member)
        return allowed
    except (RedisError, TypeError, ValueError, AttributeError):
        return None


def make_limiter(spec: str) -> Callable[[Request], None]:
    """Build a FastAPI dependency that enforces the given limit per-IP."""
    count, window = parse_limit(spec)

    def dep(request: Request) -> None:
        if _is_disabled():
            return
        ip = _client_ip(request)
        key = f"rl:{request.url.path}:{ip}"
        now = time.time()
        allowed = _check_redis(key, count, window, now)
        if allowed is None:
            allowed = _check_in_memory(key, count, window, now)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Try again later.",
                headers={"Retry-After": str(window)},
            )

    return dep
