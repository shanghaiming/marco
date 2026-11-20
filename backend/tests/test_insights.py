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
    # v2 sections degrade to empty rather than crash
    assert payload.charts == []
    assert payload.correlation is None
    assert payload.scorecard is None
    assert payload.ratios == []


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


# ---------------------------------------------------------------------------
# v2: scorecard / correlation / charts / ratios
# ---------------------------------------------------------------------------

def test_engine_scorecard_rules_trigger(client):
    with _session(client) as s:
        # v11 深度分级：<−1.5pp（沃尔克级）才 critical，浅倒挂为 warn
        _seed_series(s, "US_2Y10Y_SPREAD", [0.5] * 100 + [-1.6])
        payload = build_insights(s)
    sc = payload.scorecard
    assert sc is not None
    rule = next(r for r in sc.rules if r.id == "curve_2s10s")
    assert rule.triggered is True
    assert rule.severity == "critical"
    assert sc.red >= 1
    assert sc.total >= 1
    assert sc.level in ("低", "中", "高")
    assert sc.headline


def test_engine_correlation_matrix(client):
    # Multiplicative steps give EXACT daily % changes: DGS2 grows with US_SPX
    # by +g each day (r=+1), DGS10 shrinks by −g (r=−1), all levels stay > 0.
    # (Additive anti-moves would cross zero and flip their own % signs.)
    grow = [0.01 if i % 2 else 0.02 for i in range(119)]
    spx, d2, d10 = [100.0], [200.0], [100.0]
    for g in grow:
        spx.append(spx[-1] * (1 + g))
        d2.append(d2[-1] * (1 + g))
        d10.append(d10[-1] * (1 - g))
    alt = [10.0 if i % 2 else 11.0 for i in range(120)]  # variance, own rhythm
    with _session(client) as s:
        _seed_series(s, "US_SPX", spx)
        _seed_series(s, "DGS2", d2)
        _seed_series(s, "DGS10", d10)
        _seed_series(s, "VIX", alt)
        payload = build_insights(s)
    m = payload.correlation
    assert m is not None
    idx = {c: i for i, c in enumerate(m.codes)}
    assert set(idx) == {"US_SPX", "DGS2", "DGS10", "VIX"}
    assert m.matrix[idx["US_SPX"]][idx["US_SPX"]] == 1.0
    assert m.matrix[idx["US_SPX"]][idx["DGS2"]] == 1.0   # 2× co-movement
    assert m.matrix[idx["US_SPX"]][idx["DGS10"]] == -1.0
    assert m.matrix[idx["US_SPX"]][idx["VIX"]] is None or \
        isinstance(m.matrix[idx["US_SPX"]][idx["VIX"]], float)


def test_engine_charts_and_ratios_from_aligned_series(client):
    n = 300
    cn = [3.0 + i * 0.001 for i in range(n)]
    us = [4.0 - i * 0.001 for i in range(n)]
    gold = [1800.0 + 5 * i for i in range(60)]
    copper = [8000.0 + 10 * i for i in range(60)]
    with _session(client) as s:
        _seed_series(s, "CN_GOV_YIELD_10Y", cn)
        _seed_series(s, "DGS10", us)
        _seed_series(s, "IMF_GOLD", gold, daily=False)
        _seed_series(s, "IMF_COPPER", copper, daily=False)
        payload = build_insights(s)

    chart = next((c for c in payload.charts if c.id == "cn_us_10y"), None)
    assert chart is not None
    assert len(chart.dates) >= 60
    assert chart.ref_line == 0.0
    spread = chart.series[0]
    assert abs(spread.values[-1] - (cn[-1] - us[-1])) < 1e-6

    ratio = next(r for r in payload.ratios if r.id == "cn_us_10y")
    assert ratio.unit == "pp"
    assert ratio.percentile_5y is not None
    cg = next(r for r in payload.ratios if r.id == "copper_gold")
    assert cg.latest is not None and cg.latest > 0
    assert cg.note


def test_engine_thermometer_spark_and_trend(client):
    vals = [float(i) for i in range(1, 101)]  # rising → trend +1
    with _session(client) as s:
        _seed_series(s, "CN_CPI_YOY", vals, daily=False)
        payload = build_insights(s)
    row = next(r for r in payload.thermometer if r.code == "CN_CPI_YOY")
    assert row.trend == 1
    assert 0 < len(row.spark) <= 90
