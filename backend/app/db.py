"""Database engine and session factory."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings


def make_engine(settings: Settings | None = None):
    """Create a SQLAlchemy engine from settings."""
    settings = settings or get_settings()
    connect_args = {}
    if settings.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
        future=True,
    )


def make_session_factory(engine) -> sessionmaker[Session]:
    """Create a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


_engine = None
_session_factory: sessionmaker[Session] | None = None
_redis_client = None
_redis_unavailable = False


def get_engine():
    """Lazy singleton engine."""
    global _engine
    if _engine is None:
        _engine = make_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Lazy singleton session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = make_session_factory(get_engine())
    return _session_factory


def get_redis_client():
    """Return a Redis client, or None if Redis is not reachable.

    Used by the rate limiter. Cached after first successful connection.
    On failure, marks Redis unavailable so callers fall back to in-memory.
    """
    global _redis_client, _redis_unavailable
    if _redis_client is not None:
        return _redis_client
    if _redis_unavailable:
        return None
    try:
        import redis  # type: ignore[import-untyped]

        settings = get_settings()
        client = redis.from_url(settings.redis_url, socket_connect_timeout=1)
        client.ping()
        _redis_client = client
        return client
    except Exception:
        # Redis is optional — fall back to in-memory limiter
        _redis_unavailable = True
        return None


def reset_engine_cache() -> None:
    """Test helper to force re-creation of engine."""
    global _engine, _session_factory, _redis_client, _redis_unavailable
    _engine = None
    _session_factory = None
    _redis_client = None
    _redis_unavailable = False


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()
