"""Tests for PBoC connector."""
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pandas as pd
import pytest

from app.connectors import pboc as pboc_module
from app.connectors.base import BaseConnector
from app.connectors.pboc import PbocConnector


@pytest.fixture(autouse=True)
def _clear_cache():
    """Clear lru_cache between tests so mocks are picked up."""
    pboc_module._fetch_bond_china_yield_cached.cache_clear()
    yield
    pboc_module._fetch_bond_china_yield_cached.cache_clear()


def _fake_bond_yield_df():
    return pd.DataFrame(
        {
            "曲线名称": [
                "中债国债收益率曲线",
                "中债国债收益率曲线",
                "中债商业银行普通债收益率曲线(AAA)",  # filtered out
            ],
            "日期": [
                datetime(2026, 7, 16, tzinfo=UTC),
                datetime(2026, 7, 17, tzinfo=UTC),
                datetime(2026, 7, 17, tzinfo=UTC),
            ],
            "3月": [1.0998, 1.0910, 1.4],
            "1年": [1.1297, 1.1441, 1.5],
            "10年": [1.7437, 1.7404, 2.0],
            "30年": [2.2515, 2.2425, 2.5],
        }
    )


def _fake_rrr_df():
    return pd.DataFrame(
        {
            "公布时间": [
                datetime(2026, 5, 15, tzinfo=UTC),
                datetime(2026, 2, 5, tzinfo=UTC),
            ],
            "生效时间": [
                datetime(2026, 5, 20, tzinfo=UTC),
                datetime(2026, 2, 10, tzinfo=UTC),
            ],
            "大型金融机构-调整前": [9.5, 9.75],
            "大型金融机构-调整后": [9.25, 9.5],
            "大型金融机构-调整幅度": [-0.25, -0.25],
            "中小金融机构-调整前": [6.5, 6.75],
            "中小金融机构-调整后": [6.25, 6.5],
            "中小金融机构-调整幅度": [-0.25, -0.25],
            "消息公布次日指数涨跌-上证": [None, None],
            "消息公布次日指数涨跌-深证": [None, None],
            "备注": [None, None],
        }
    )


def _fake_shibor_df():
    return pd.DataFrame(
        {
            "日期": [
                datetime(2026, 7, 16, tzinfo=UTC),
                datetime(2026, 7, 17, tzinfo=UTC),
                datetime(2026, 7, 20, tzinfo=UTC),
            ],
            "O/N-定价": [1.3890, 1.3971, 1.4120],
            "1W-定价": [1.440, 1.435, 1.431],
            "1M-定价": [1.45, 1.46, 1.46],
            "1Y-定价": [1.4715, 1.4722, 1.4722],
        }
    )


def test_source_code():
    assert PbocConnector.source_code == "pboc"


def test_connector_is_base_connector_subclass():
    assert issubclass(PbocConnector, BaseConnector)


def test_enabled_default_true():
    assert PbocConnector().enabled is True


def test_list_indicators_has_expected_codes():
    codes = {i.code for i in PbocConnector().list_indicators()}
    assert {
        "CN_GOV_YIELD_3M",
        "CN_GOV_YIELD_1Y",
        "CN_GOV_YIELD_10Y",
        "CN_GOV_YIELD_30Y",
        "CN_RRR_LARGE_BANKS",
        "CN_SHIBOR_ON",
        "CN_SHIBOR_1W",
        "CN_SHIBOR_1M",
        "CN_SHIBOR_1Y",
    } <= codes


def test_fetch_unknown_returns_empty():
    assert PbocConnector().fetch_series("UNKNOWN") == []


def test_fetch_cn_gov_yield_10y(monkeypatch):
    monkeypatch.setattr(
        pboc_module.ak, "bond_china_yield", lambda **kw: _fake_bond_yield_df()
    )
    obs = PbocConnector().fetch_series("CN_GOV_YIELD_10Y")
    # Fake df has 2 gov rows + 1 AAA row, fetched 5x (one per year in cache).
    # After filtering to gov curve, 2 unique rows * 5 years = 10 obs.
    assert all(o.source_series_id == "CN_GOV_YIELD_10Y" for o in obs)
    assert all(o.value in (Decimal("1.7437"), Decimal("1.7404")) for o in obs)
    assert any(o.timestamp == datetime(2026, 7, 16, tzinfo=UTC) for o in obs)
    assert any(o.timestamp == datetime(2026, 7, 17, tzinfo=UTC) for o in obs)


def test_fetch_cn_gov_yield_filters_non_gov_curve(monkeypatch):
    """Only 中债国债收益率曲线 rows should pass — not AAA corporate or bank bond curves."""
    monkeypatch.setattr(
        pboc_module.ak, "bond_china_yield", lambda **kw: _fake_bond_yield_df()
    )
    c = PbocConnector()
    obs_3m = c.fetch_series("CN_GOV_YIELD_3M")
    obs_30y = c.fetch_series("CN_GOV_YIELD_30Y")
    # AAA curve (3.5% / 5.0%) never appears
    assert all(o.value != Decimal("1.4") for o in obs_3m)
    assert all(o.value != Decimal("2.5") for o in obs_30y)
    assert obs_3m[0].value == Decimal("1.0998")
    assert obs_30y[-1].value == Decimal("2.2425")


def test_bond_china_yield_uses_cache(monkeypatch):
    """bond_china_yield is fetched 5x per cache miss (one per year), cached across indicators."""
    call_count = {"n": 0}

    def _fake(**kw):
        call_count["n"] += 1
        return _fake_bond_yield_df()

    monkeypatch.setattr(pboc_module.ak, "bond_china_yield", _fake)
    c = PbocConnector()
    c.fetch_series("CN_GOV_YIELD_3M")  # populates cache: 5 calls
    n_after_first = call_count["n"]
    assert n_after_first == 5
    c.fetch_series("CN_GOV_YIELD_10Y")  # cache hit
    c.fetch_series("CN_GOV_YIELD_30Y")  # cache hit
    assert call_count["n"] == n_after_first  # no additional calls


def test_fetch_rrr_uses_announcement_date(monkeypatch):
    """RRR observations should key on 公布时间 (announcement), not 生效时间 (effective)."""
    monkeypatch.setattr(
        pboc_module.ak,
        "macro_china_reserve_requirement_ratio",
        lambda: _fake_rrr_df(),
    )
    obs = PbocConnector().fetch_series("CN_RRR_LARGE_BANKS")
    assert len(obs) == 2
    # Sorted by announcement date descending in source df
    assert obs[0].timestamp == datetime(2026, 5, 15, tzinfo=UTC)
    assert obs[0].value == Decimal("9.25")
    assert obs[1].timestamp == datetime(2026, 2, 5, tzinfo=UTC)
    assert obs[1].value == Decimal("9.5")


def test_fetch_shibor_on(monkeypatch):
    monkeypatch.setattr(
        pboc_module.ak, "macro_china_shibor_all", lambda: _fake_shibor_df()
    )
    obs = PbocConnector().fetch_series("CN_SHIBOR_ON")
    assert len(obs) == 3
    assert obs[0].value == Decimal("1.3890")
    assert obs[2].value == Decimal("1.4120")
    assert obs[0].source_series_id == "CN_SHIBOR_ON"


def test_fetch_shibor_1y(monkeypatch):
    monkeypatch.setattr(
        pboc_module.ak, "macro_china_shibor_all", lambda: _fake_shibor_df()
    )
    obs = PbocConnector().fetch_series("CN_SHIBOR_1Y")
    assert len(obs) == 3
    assert obs[-1].value == Decimal("1.4722")


def test_date_range_filter(monkeypatch):
    monkeypatch.setattr(
        pboc_module.ak, "macro_china_shibor_all", lambda: _fake_shibor_df()
    )
    c = PbocConnector()
    obs = c.fetch_series(
        "CN_SHIBOR_ON",
        start=datetime(2026, 7, 17).date(),
        end=datetime(2026, 7, 18).date(),
    )
    assert [o.timestamp.day for o in obs] == [17]


def test_fetch_handles_exception(monkeypatch):
    def _boom():
        raise RuntimeError("network")

    monkeypatch.setattr(pboc_module.ak, "macro_china_shibor_all", _boom)
    with pytest.raises(RuntimeError, match="PBoC"):
        PbocConnector().fetch_series("CN_SHIBOR_ON")


def test_fetch_handles_empty(monkeypatch):
    monkeypatch.setattr(
        pboc_module.ak,
        "macro_china_shibor_all",
        lambda: pd.DataFrame([], columns=["日期", "O/N-定价"]),
    )
    assert PbocConnector().fetch_series("CN_SHIBOR_ON") == []


def test_fetch_handles_missing_columns(monkeypatch):
    """Missing column should produce empty list, not raise."""
    monkeypatch.setattr(
        pboc_module.ak,
        "macro_china_shibor_all",
        lambda: pd.DataFrame({"wrong": [1, 2]}),
    )
    assert PbocConnector().fetch_series("CN_SHIBOR_ON") == []


def test_simple_kind_missing_attr_returns_empty(monkeypatch):
    """If akshare lacks the expected function, return empty (defensive)."""
    monkeypatch.setattr(
        pboc_module.ak, "macro_china_shibor_all", lambda: _fake_shibor_df()
    )
    # Force AttributeError path by patching _SERIES_MAPPING to a missing fn
    original = pboc_module._SERIES_MAPPING["CN_SHIBOR_ON"]
    pboc_module._SERIES_MAPPING["CN_SHIBOR_ON"] = ("simple", "nonexistent_fn_xyz", original[2])
    try:
        assert PbocConnector().fetch_series("CN_SHIBOR_ON") == []
    finally:
        pboc_module._SERIES_MAPPING["CN_SHIBOR_ON"] = original
