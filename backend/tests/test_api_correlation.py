"""Integration tests for /api/analytics/correlation."""
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import reset_settings_cache
from app.db import get_db, reset_engine_cache
from app.main import app, seed_data_sources
from app.models import Base, DataSource, Indicator, SeriesMetadata, TimeSeries


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    reset_engine_cache()
    reset_settings_cache()

    import app.db as db_module

    db_module._engine = engine
    db_module._session_factory = factory

    def _override_get_db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db

    with factory() as s:
        seed_data_sources(s)

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def _auth_header(client: TestClient) -> dict:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _seed_indicator_with_values(code: str, values: list[float]) -> str:
    from app.db import get_session_factory

    with get_session_factory()() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code=code,
            name=f"Test {code}",
            source_id=src.id,
            frequency="D",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id=code, frequency="D")
        s.add(sm)
        s.commit()
        for i, v in enumerate(values):
            s.add(
                TimeSeries(
                    series_id=sm.id,
                    timestamp=datetime(2024, 1, i + 1, tzinfo=UTC),
                    value=Decimal(str(v)),
                )
            )
        s.commit()
        return ind.code


def test_correlation_requires_auth(client):
    resp = client.get("/api/analytics/correlation", params={"a": "X", "b": "Y"})
    assert resp.status_code == 401


def test_correlation_rejects_same_indicator(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3])
    resp = client.get("/api/analytics/correlation", params={"a": "A", "b": "A"}, headers=h)
    assert resp.status_code == 400


def test_correlation_rejects_unknown_indicator(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3])
    resp = client.get(
        "/api/analytics/correlation",
        params={"a": "A", "b": "DOES_NOT_EXIST"},
        headers=h,
    )
    assert resp.status_code == 404


def test_correlation_perfect_positive(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3, 4, 5])
    _seed_indicator_with_values("B", [2, 4, 6, 8, 10])
    resp = client.get("/api/analytics/correlation", params={"a": "A", "b": "B"}, headers=h)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["indicator_a"] == "A"
    assert body["indicator_b"] == "B"
    assert body["n"] == 5
    assert body["pearson_r"] is not None
    assert abs(body["pearson_r"] - 1.0) < 1e-9
    assert len(body["scatter"]) == 5
    assert body["scatter"][0]["x"] == 1.0
    assert body["scatter"][0]["y"] == 2.0


def test_correlation_perfect_negative(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3, 4])
    _seed_indicator_with_values("B", [10, 8, 6, 4])
    resp = client.get("/api/analytics/correlation", params={"a": "A", "b": "B"}, headers=h)
    body = resp.json()
    assert body["pearson_r"] is not None
    assert abs(body["pearson_r"] - (-1.0)) < 1e-9


def test_correlation_zero_when_uncorrelated(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [-1, 1, -1, 1])
    _seed_indicator_with_values("B", [1, 1, -1, -1])
    resp = client.get("/api/analytics/correlation", params={"a": "A", "b": "B"}, headers=h)
    body = resp.json()
    assert body["pearson_r"] is not None
    assert abs(body["pearson_r"]) < 1e-9


def test_correlation_returns_empty_when_no_overlap(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3])
    # B has only 2 obs and dates don't overlap (dates 1..3 vs 4..5 from second call)
    # Actually both use days 1..N. Let me make B have non-overlapping dates directly.
    from app.db import get_session_factory

    with get_session_factory()() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="NONOVERLAP",
            name="No overlap",
            source_id=src.id,
            frequency="D",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id="NONOVERLAP", frequency="D")
        s.add(sm)
        s.commit()
        # dates in 2030
        for i, v in enumerate([100.0, 200.0]):
            s.add(
                TimeSeries(
                    series_id=sm.id,
                    timestamp=datetime(2030, 1, i + 1, tzinfo=UTC),
                    value=Decimal(str(v)),
                )
            )
        s.commit()

    resp = client.get(
        "/api/analytics/correlation",
        params={"a": "A", "b": "NONOVERLAP"},
        headers=h,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["n"] == 0
    assert body["pearson_r"] is None
    assert body["scatter"] == []


def test_correlation_rolling_window(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3, 4, 5, 6, 7, 8])
    _seed_indicator_with_values("B", [2, 4, 6, 8, 10, 12, 14, 16])
    resp = client.get(
        "/api/analytics/correlation",
        params={"a": "A", "b": "B", "rolling": 3},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["rolling_window"] == 3
    assert len(body["rolling"]) == 6  # 8 - 3 + 1
    # Each rolling r should be ~1.0 (perfectly aligned series)
    for pt in body["rolling"]:
        assert abs(pt["y"] - 1.0) < 1e-9


def test_correlation_has_cache_headers(client):
    h = _auth_header(client)
    _seed_indicator_with_values("A", [1, 2, 3])
    _seed_indicator_with_values("B", [2, 4, 6])
    resp = client.get("/api/analytics/correlation", params={"a": "A", "b": "B"}, headers=h)
    assert resp.headers["Cache-Control"].startswith("private")
    assert "Authorization" in resp.headers["Vary"]
