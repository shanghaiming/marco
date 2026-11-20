"""Tests for the macro regime classifier (pure functions + engine wiring)."""
from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analysis.engine import build_insights
from app.analysis.regime import (
    CRISIS,
    GOLDILOCKS,
    GROWTH_SCARE,
    INFLATION,
    STAGFLATION,
    build_regime_state,
)
from app.config import reset_settings_cache
from app.db import reset_engine_cache
from app.models import Base, Indicator, SeriesMetadata, TimeSeries


def _mk(vals: list[float], start: date = date(2020, 1, 1)) -> tuple[list[datetime], list[float]]:
    dates = [datetime(start.year, start.month, start.day) + timedelta(days=i) for i in range(len(vals))]
    return (dates, vals)


def _spx_up(n: int = 900) -> list[float]:
    return [4000 + 2.0 * i for i in range(n)]  # steady bull, always above 200dma


def _spx_top_then_down(n: int = 900, turn: int = 700) -> list[float]:
    vals = []
    for i in range(n):
        if i < turn:
            vals.append(4000 + 2.0 * i)
        else:
            vals.append(4000 + 2.0 * turn - 8.0 * (i - turn))
    return vals  # ends well below its 200dma


def _vix_calm_then_spike(n: int = 900, spike: int = 60, level: float = 45.0) -> list[float]:
    return _vix_calm(n - spike) + [level] * spike


def _vix_calm(n: int = 900) -> list[float]:
    # secular vol decline with a small wiggle — final value sits near its own
    # floor, so its trailing percentile is LOW (an alternating two-value series
    # would make every other day rank 1.0 and falsely trigger "crisis").
    return [25.0 - 13.0 * i / n + (1.0 if i % 2 else -1.0) for i in range(n)]


def _bei(n: int, level: float) -> list[float]:
    return [level] * n


# ---------------------------------------------------------------------------
# classification
# ---------------------------------------------------------------------------

def test_regime_goldilocks_on_calm_bull():
    r = build_regime_state(
        spx=_mk(_spx_up()), vix=_mk(_vix_calm()), hy=None, bei=_mk(_bei(900, 2.0)), dgs10=None
    )
    assert r is not None
    assert r.label == GOLDILOCKS
    assert r.score is not None and r.score > 50
    assert r.n_total > 0
    assert any(f.id == "trend" for f in r.features)


def test_regime_crisis_when_vix_spike():
    r = build_regime_state(
        spx=_mk(_spx_up()), vix=_mk(_vix_calm_then_spike()), hy=None,
        bei=_mk(_bei(900, 2.0)), dgs10=None,
    )
    assert r is not None
    assert r.label == CRISIS
    assert r.score < 50
    # streak must start at/after the spike window began (day 840 ≈ 2022-04-21)
    assert r.since is not None and r.since >= "2022-04"


def test_regime_stagflation_and_growth_scare():
    # inflation hot + equities below trend → stagflation
    r = build_regime_state(
        spx=_mk(_spx_top_then_down()), vix=_mk(_vix_calm()), hy=None,
        bei=_mk(_bei(900, 3.2)), dgs10=None,
    )
    assert r.label == STAGFLATION
    # same selloff but tame inflation → growth scare
    r2 = build_regime_state(
        spx=_mk(_spx_top_then_down()), vix=_mk(_vix_calm()), hy=None,
        bei=_mk(_bei(900, 2.0)), dgs10=None,
    )
    assert r2.label == GROWTH_SCARE


def test_regime_inflation_hot_with_bull():
    r = build_regime_state(
        spx=_mk(_spx_up()), vix=_mk(_vix_calm()), hy=None,
        bei=_mk(_bei(900, 3.2)), dgs10=None,
    )
    assert r.label == INFLATION


def test_regime_hy_tolerance_picks_up_offset_series():
    # HY lags the equity calendar by one day — must still count as stress.
    spx = _mk(_spx_up())
    vix = _mk(_vix_calm())
    n = 900
    hy_vals = [3.0 if i % 2 else 3.2 for i in range(n - 60)] + [8.0] * 60
    hy_dates = [datetime(2020, 1, 2) + timedelta(days=i) for i in range(n)]  # +1d offset
    r = build_regime_state(spx=spx, vix=vix, hy=(hy_dates, hy_vals), bei=None, dgs10=None)
    assert r is not None
    assert r.label == CRISIS
    assert any(f.id == "hy" for f in r.features)


def test_regime_backtest_stats_and_determinism():
    args = dict(
        spx=_mk(_spx_top_then_down()), vix=_mk(_vix_calm()), hy=None,
        bei=_mk(_bei(900, 3.2)), dgs10=None,
    )
    r1 = build_regime_state(**args)
    r2 = build_regime_state(**args)
    assert r1 == r2  # deterministic
    rows = {b.regime: b for b in r1.backtest}
    assert rows  # backtest populated
    total = sum(b.days for b in r1.backtest)
    assert 0 < total <= r1.n_total
    # the constructed top-and-down market: stagflation days must have negative fwd20
    st = rows.get(STAGFLATION)
    if st and st.days >= 10:
        assert st.fwd20_mean_pct < 0


def test_regime_none_when_missing_or_short():
    assert build_regime_state(None, None, None, None, None) is None
    assert build_regime_state(_mk([1.0] * 100), None, None, None, None) is None


# ---------------------------------------------------------------------------
# engine wiring
# ---------------------------------------------------------------------------

@pytest.fixture
def session():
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
    yield factory()
    reset_engine_cache()


def _seed(session, code: str, vals: list[float]) -> None:
    ind = Indicator(code=code, name=code, source_id=1, frequency="D", unit="")
    session.add(ind)
    session.flush()
    sm = SeriesMetadata(indicator_id=ind.id, source_series_id=code, frequency="D")
    session.add(sm)
    session.flush()
    start = datetime.now() - timedelta(days=len(vals))
    for i, v in enumerate(vals):
        session.add(TimeSeries(series_id=sm.id, timestamp=start + timedelta(days=i), value=str(v)))
    session.commit()


def test_build_insights_includes_regime_and_narrative_line(session):
    _seed(session, "US_SPX", _spx_up())
    _seed(session, "VIX", _vix_calm())
    _seed(session, "T10YIE", _bei(900, 2.0))
    payload = build_insights(session)
    assert payload.regime is not None
    assert payload.regime.label == GOLDILOCKS
    assert payload.narrative[0].startswith("【市场状态】")
    assert payload.regime.label in payload.narrative[0]


def test_build_insights_regime_none_on_empty_db(session):
    payload = build_insights(session)
    assert payload.regime is None
