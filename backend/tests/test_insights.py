"""Tests for the think-tank insights engine and API."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analysis.engine import build_insights
from app.config import reset_settings_cache
from app.db import get_db, reset_engine_cache
from app.main import app, seed_data_sources
from app.models import Base, Indicator, SeriesMetadata, TimeSeries


@pytest.fixture
def client():
    """In-memory DB + TestClient (mirrors test_api setup)."""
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


def _seed_series(session, code: str, values: list[float], *, daily=True, name: str | None = None):
    """Insert an indicator + series with the given ascending values."""
    ind = Indicator(
        code=code,
        name=name or code,
        source_id=1,
        frequency="D" if daily else "M",
        unit="",
    )
    session.add(ind)
    session.flush()
    sm = SeriesMetadata(indicator_id=ind.id, source_series_id=code, frequency=ind.frequency)
    session.add(sm)
    session.flush()
    now = datetime.now(UTC).replace(tzinfo=None)
    step = timedelta(days=1) if daily else timedelta(days=30)
    start = now - step * len(values)
    for i, v in enumerate(values):
        session.add(
            TimeSeries(series_id=sm.id, timestamp=start + step * (i + 1), value=str(v))
        )
    session.commit()
    return sm


def _session(client):  # noqa: ANN001
    from app.db import get_session_factory

    return get_session_factory()()


def test_engine_on_empty_db_returns_valid_payload(client):
    with _session(client) as s:
        payload = build_insights(s)
    assert payload.narrative  # narrative always present
    assert payload.movers_up == []
    assert payload.signals == []


def test_engine_curve_inversion_emits_critical(client):
    vals = [0.5] * 100 + [-0.4]  # long healthy history, now inverted
    with _session(client) as s:
        _seed_series(s, "US_2Y10Y_SPREAD", vals)
        payload = build_insights(s)
    sig = next(x for x in payload.signals if x.id == "curve_2s10s")
    assert sig.severity == "critical"
    assert "倒挂" in sig.title


def test_engine_pmi_below_50_warns(client):
    vals = [50.8, 50.5, 50.2, 49.9, 49.7, 49.4, 49.2]
    with _session(client) as s:
        _seed_series(s, "CN_PMI_MANUFACTURING", vals, daily=False)
        payload = build_insights(s)
    sig = next(x for x in payload.signals if x.id == "cn_pmi")
    assert sig.severity == "warn"
    assert "收缩" in sig.detail


def test_engine_movers_ranked_by_sigma(client):
    # S&P flat then a large jump → should top movers_up with sigma_5d > 2.
    spx = [4000.0 + (5.0 if i % 2 else -5.0) for i in range(80)] + [4400.0]
    # VIX flat → tiny sigma, lands in movers_down.
    vix = [15.0 + (0.05 if i % 2 else -0.05) for i in range(80)] + [15.0]
    with _session(client) as s:
        _seed_series(s, "US_SPX", spx)
        _seed_series(s, "VIX", vix)
        payload = build_insights(s)
    up_codes = [m.code for m in payload.movers_up]
    assert "US_SPX" in up_codes
    top = next(m for m in payload.movers_up if m.code == "US_SPX")
    assert top.sigma_5d is not None and top.sigma_5d > 2.0
    assert len(top.spark) == 60


def test_engine_thermometer_percentiles(client):
    vals = [float(i) for i in range(1, 101)]  # latest = max → 100th pct
    with _session(client) as s:
        _seed_series(s, "CN_CPI_YOY", vals, daily=False)
        payload = build_insights(s)
    row = next(r for r in payload.thermometer if r.code == "CN_CPI_YOY")
    assert row.percentile == 100.0
    assert row.group == "通胀"
    assert row.lo == 1.0 and row.hi == 100.0


def test_engine_missing_series_never_crashes(client):
    """Only one exotic series exists — everything else must degrade silently."""
    with _session(client) as s:
        _seed_series(s, "WTI", [70.0 + i * 0.01 for i in range(400)])
        payload = build_insights(s)
    assert isinstance(payload.narrative, list) and payload.narrative
    assert all(s.severity in ("critical", "warn", "info") for s in payload.signals)


def test_api_insights_endpoint(client):
    vals = [0.5] * 100 + [-0.4]
    with _session(client) as s:
        _seed_series(s, "US_2Y10Y_SPREAD", vals)

    login = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    token = login.json()["access_token"]
    resp = client.get("/api/insights", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for key in ("as_of", "narrative", "movers_up", "movers_down", "thermometer", "signals"):
        assert key in body
    assert resp.headers["cache-control"] == "private, max-age=60"


def test_api_insights_requires_auth(client):
    resp = client.get("/api/insights")
    assert resp.status_code == 401
