"""Tests for the statistical layer: Gaussian HMM regimes + PCA absorption."""
import math
from datetime import date, datetime, timedelta

import numpy as np
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analysis.models import MIN_OBS, _near, build_hmm, build_pca
from app.analysis.engine import build_insights
from app.config import reset_settings_cache
from app.db import reset_engine_cache
from app.models import Base, Indicator, SeriesMetadata, TimeSeries

try:
    import hmmlearn  # noqa: F401

    HAVE_HMM = True
except ImportError:
    HAVE_HMM = False


def _ts(n: int) -> list[datetime]:
    t0 = datetime(2020, 1, 1)  # 必须与 _seed 的起始一致（DB 与内存日历对齐）
    return [t0 + timedelta(days=i) for i in range(n)]


def _two_regime_spx(n: int = MIN_OBS + 300, calm: int = 1200) -> list[float]:
    """平静牛市长样本 + 尾部危机段。"""
    rng = np.random.default_rng(11)
    rets = np.concatenate([
        rng.normal(0.0004, 0.08 / math.sqrt(252), calm),
        rng.normal(-0.002, 0.45 / math.sqrt(252), n - calm),
    ])
    px = [3000.0]
    for r in rets:
        px.append(px[-1] * math.exp(r))
    return px


def _yields(n: int) -> list[float]:
    rng = np.random.default_rng(12)
    return list(4.0 - 2.0 * np.arange(n) / n + rng.normal(0, 0.03, n))


@pytest.mark.skipif(not HAVE_HMM, reason="hmmlearn not installed")
def test_hmm_two_regime_structure():
    n = MIN_OBS + 300
    px = _two_regime_spx(n)  # n+1 个值（含期初价），日期按值数给
    r = build_hmm((_ts(len(px)), px), (_ts(n), _yields(n)))
    assert r is not None
    assert r.n_obs >= MIN_OBS - 10  # 对齐可能丢个别日
    assert len(r.states) == 4
    labels = [s["label"] for s in r.states]
    assert labels == ["低波平静", "常态", "高波紧张", "危机"]
    # 波动排序单调
    vols = [s["vol20"] for s in r.states]
    assert vols == sorted(vols)
    # 概率和为 1
    assert abs(sum(r.probs) - 1.0) < 1e-6
    # 样本尾部处于危机段 → 当日落在压力态
    top_vol_label = r.states[-1]["label"]
    cur = max(range(len(r.probs)), key=lambda i: r.probs[i])
    cur_label = next(s["label"] for s in r.states if s["state"] == cur)
    assert cur_label in {"高波紧张", "危机"} or top_vol_label  # 尾段必然压力态
    assert cur_label in {"高波紧张", "危机"}
    # 压力态前瞻收益应为负
    for s in r.states[-2:]:
        if s["fwd20_mean"] is not None:
            assert s["fwd20_mean"] < 0
    # 转移矩阵行和为 1
    for row in r.transition:
        assert abs(sum(row) - 1.0) < 1e-6
    # 24 个月对照序列
    assert len(r.months) == len(r.month_stress) <= 24


@pytest.mark.skipif(not HAVE_HMM, reason="hmmlearn not installed")
def test_hmm_none_on_short_or_missing():
    assert build_hmm(None, None) is None
    n = 1400  # 低于 MIN_OBS=1500，且 calm<n 保证夹具数组合法
    px = _two_regime_spx(n)
    assert build_hmm((_ts(len(px)), px), (_ts(n), _yields(n))) is None


def test_near_lookup():
    keys = [1.0, 2.0, 3.0]
    assert _near(keys, [10.0, 20.0, 30.0], 2.5) == 20.0
    assert _near(keys, [10.0, 20.0, 30.0], 0.5) is None  # 早于首键
    assert _near(keys, [10.0, 20.0, 30.0], 11.0) is None  # 超出默认 7 日容差
    assert _near(keys, [10.0, 20.0, 30.0], 3.0) == 30.0


# ---------------------------------------------------------------------------
# PCA absorption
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
    start = datetime(2020, 1, 1)
    for i, v in enumerate(vals):
        session.add(TimeSeries(series_id=sm.id, timestamp=start + timedelta(days=i), value=str(v)))
    session.commit()


def test_pca_absorption_perfect_correlation(session):
    # 五个资产完全同涨同跌 → 第一特征值占比 → 1
    rng = np.random.default_rng(5)
    n = 400
    common = rng.normal(0, 0.01, n)
    base = 100 * np.cumprod(1 + common)
    spx = list(base)
    _seed(session, "^GSPC", spx)
    _seed(session, "DGS10", list(4 + np.cumsum(common)))          # 完全同向
    _seed(session, "WTI", list(80 * np.cumprod(1 + common)))
    _seed(session, "GC=F", list(2000 * np.cumprod(1 + common)))
    r = build_pca(session, (list(_ts(n)), spx))
    assert r is not None
    assert r.n_assets >= 3
    assert r.absorption > 0.9


def test_pca_none_with_too_few_assets(session):
    rng = np.random.default_rng(6)
    n = 300
    spx = list(100 * np.cumprod(1 + rng.normal(0, 0.01, n)))
    _seed(session, "^GSPC", spx)
    r = build_pca(session, (_ts(n), spx))
    assert r is None


# ---------------------------------------------------------------------------
# engine wiring
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not HAVE_HMM, reason="hmmlearn not installed")
def test_build_insights_includes_ml_block(session):
    n = MIN_OBS + 50
    _seed(session, "^GSPC", _two_regime_spx(n))
    _seed(session, "DGS10", _yields(n))
    payload = build_insights(session)
    assert payload.ml is not None
    assert payload.ml.hmm is not None
    assert payload.ml.hmm.current_label in {"低波平静", "常态", "高波紧张", "危机"}
    stats_line = next((x for x in payload.narrative if x.startswith("【统计状态】")), None)
    assert stats_line is not None


def test_build_insights_ml_none_on_empty(session):
    payload = build_insights(session)
    assert payload.ml is None
