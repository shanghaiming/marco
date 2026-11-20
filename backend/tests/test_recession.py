"""Tests for the walk-forward recession classifier."""
from datetime import datetime

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analysis.recession import MIN_ROWS, _monthly, build_panel, build_recession_model
from app.config import reset_settings_cache
from app.db import reset_engine_cache
from app.models import Base, Indicator, SeriesMetadata, TimeSeries

try:
    import sklearn  # noqa: F401

    HAVE_SK = True
except ImportError:
    HAVE_SK = False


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


def _months(n: int) -> list[datetime]:
    """1980-01 起的 n 个月初。"""
    return [datetime(1980 + i // 12, i % 12 + 1, 1) for i in range(n)]


def _seed_panel(s, values: dict[str, list[float]], skip: dict[str, int] | None = None) -> None:
    """每个 code 一个 Indicator（load_full_series 按 Indicator.code 查找）。

    skip={code: 月序号} 在该月留洞（测单月插值）。
    """
    for code, vals in values.items():
        ind = Indicator(code=code, name=code, source_id=1, frequency="M", unit="")
        s.add(ind)
        s.flush()
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id=code, frequency="M")
        s.add(sm)
        s.flush()
        hole = (skip or {}).get(code)
        for i, (ts, v) in enumerate(zip(_months(len(vals)), vals)):
            if hole is not None and i == hole:
                continue  # 制造单月缺值
            s.add(TimeSeries(series_id=sm.id, timestamp=ts, value=str(v)))
    s.commit()


def _synthetic(n: int = 600) -> dict[str, list[float]]:
    """每 ~10 年一次衰退（6 个月）；衰退前 12 个月利差走扩+曲线倒挂。

    4 段衰退（n/5, 2n/5, 3n/5, 4n/5）保证 walk-forward（首训 240 个月）
    的训练集与样本外都各含衰退段。
    """
    rec_starts = [n // 5, 2 * n // 5, 3 * n // 5, 4 * n // 5]
    rec = [0.0] * n
    for st in rec_starts:
        for i in range(st, st + 6):
            rec[i] = 1.0
    pre = {i for st in rec_starts for i in range(st - 12, st)}
    during = {i for i in range(n) if rec[i] == 1.0}

    rng = np.random.default_rng(7)
    vals: dict[str, list[float]] = {"USREC": rec}
    gs10 = [6.0 + 0.1 * rng.normal() for _ in range(n)]
    vals["GS10"] = gs10
    vals["GS1"] = [v - (-1.5 if i in pre else 1.0) for i, v in enumerate(gs10)]
    vals["FEDFUNDS"] = [5.0] * n
    vals["BAA_SPREAD"] = [3.2 if i in pre else (3.5 if i in during else 1.5) for i in range(n)]
    vals["NFCI"] = [0.9 if i in pre else (1.2 if i in during else -0.3) for i in range(n)]
    vals["UNRATE"] = [8.0 if i in during else 5.0 for i in range(n)]
    vals["CFNAI"] = [-0.3 if i in pre else (-1.5 if i in during else 0.0) for i in range(n)]
    vals["CAP_UTIL"] = [70.0 if i in during else 81.0 for i in range(n)]
    vals["INDPRO"] = list(100.0 * np.array([0.995 if i in during else 1.0 for i in range(n)]).cumprod())
    vals["PAYEMS"] = list(130000 * np.array([0.997 if i in during else 1.001 for i in range(n)]).cumprod())
    vals["CPIAUCSL"] = list(100 * 1.002 ** np.arange(n))
    vals["M2"] = list(1000 * 1.006 ** np.arange(n))
    vals["UMCSENT"] = [60.0 if i in during else 95.0 for i in range(n)]
    vals["PSAVERT"] = [7.0] * n
    # v2 特征：CLI 在衰退前走弱、许可同步放缓、粘性 CPI 缓行
    vals["CLI_US"] = [98.5 if i in pre else (97.0 if i in during else 100.5) for i in range(n)]
    vals["PERMITS"] = [1100.0 if i in pre else (900.0 if i in during else 1400.0) for i in range(n)]
    vals["STICKY_CORE_CPI"] = [3.2 if i in pre else (2.0 if i in during else 2.5) for i in range(n)]
    return vals


@pytest.mark.skipif(not HAVE_SK, reason="sklearn not installed")
def test_recession_model_learns_synthetic_signal(session):
    vals = _synthetic()
    _seed_panel(session, vals)
    r = build_recession_model(session)
    assert r is not None
    assert r.n_obs > MIN_ROWS
    assert r.n_recessions == 4
    # 无噪信号下样本外 AUC 应显著优于随机
    assert r.auc_logit > 0.8 or r.auc_gbm > 0.8
    assert 0.0 <= r.current_prob <= 1.0
    assert len(r.prob_history) >= 60
    feats = {row["feature"] for row in r.importances}
    assert {"curve", "baa"} <= feats
    assert r.sahm is not None
    # 概率史月份升序且带衰退标记
    months = [p["month"] for p in r.prob_history]
    assert months == sorted(months)
    assert all(p["rec"] in (0, 1) for p in r.prob_history)


def test_panel_none_on_missing_series(session):
    _seed_panel(session, {"GS10": [1.0] * 50, "USREC": [0.0] * 50})
    assert build_panel(session) is None


def test_monthly_interpolates_single_hole(session):
    vals = {"X": [1.0, 2.0, 3.0, 4.0, 5.0]}
    # X 在第 2 个月（值 3.0）缺测 → 插值应给出 3.0 而非 NaN
    _seed_panel(session, vals, skip={"X": 2})
    ser = _monthly(session, "X")
    assert ser is not None
    assert not ser.isna().any()
    mar = ser[ser.index.month == 3]
    # 时间线性插值（28/59 天处）≈ 2.97，落在两侧值之间即通过
    assert mar.iloc[0] == pytest.approx(3.0, abs=0.1)
