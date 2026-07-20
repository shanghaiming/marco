"""Tests for AKShare connector."""
from datetime import UTC, datetime
from decimal import Decimal

import pandas as pd

from app.connectors.akshare import AKShareConnector, _fetch_bond_zh_us_rate


def test_source_code():
    assert AKShareConnector.source_code == "akshare"


def test_enabled_without_key():
    c = AKShareConnector()
    assert c.enabled is True


def test_list_indicators_has_china_macro():
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert "CN_CPI_YOY" in codes
    assert "CN_PPI_YOY" in codes
    assert "CN_PMI_MANUFACTURING" in codes
    assert "CN_GDP_YOY" in codes


def test_list_indicators_has_global_via_sina():
    """AKShare covers US indices, US yields, CN yields, USD/CNY via Sina."""
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert {"US_SPX", "US_IXIC", "US_DJI", "US_NDX"} <= codes
    assert {"US_YIELD_2Y", "US_YIELD_10Y", "US_YIELD_30Y"} <= codes
    assert "CN_YIELD_10Y" in codes
    assert "USDCNY" in codes


def test_fetch_cn_cpi_yoy_normalizes(monkeypatch):
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "月份": ["2024年1月份", "2024年2月份", "2024年3月份"],
            "同比增长": [0.9, 0.7, 0.1],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_cpi_yearly",
        lambda: fake_df,
    )
    obs = c.fetch_series("CN_CPI_YOY")
    assert len(obs) == 3
    assert obs[0].value == Decimal("0.9")
    assert obs[0].timestamp == datetime(2024, 1, 1, tzinfo=UTC)


def test_fetch_unknown_series_returns_empty():
    c = AKShareConnector()
    obs = c.fetch_series("UNKNOWN_CODE")
    assert obs == []


def test_fetch_handles_missing_columns(monkeypatch):
    c = AKShareConnector()
    fake_df = pd.DataFrame({"wrong_column": ["x"]})
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_cpi_yearly",
        lambda: fake_df,
    )
    obs = c.fetch_series("CN_CPI_YOY")
    assert obs == []


def test_fetch_us_index_via_sina(monkeypatch):
    """US_SPX should be fetched via ak.index_us_stock_sina(symbol='.INX')."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "date": [datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)],
            "open": [4500.0, 4550.0],
            "high": [4550.0, 4600.0],
            "low": [4480.0, 4540.0],
            "close": [4520.5, 4590.25],
            "volume": [100, 200],
            "amount": [0, 0],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.index_us_stock_sina",
        lambda symbol: fake_df,
    )
    obs = c.fetch_series("US_SPX")
    assert len(obs) == 2
    assert obs[0].source_series_id == "US_SPX"
    assert obs[0].value == Decimal("4520.5")
    assert obs[1].value == Decimal("4590.25")


def test_fetch_us_yield_via_bond_zh_us_rate(monkeypatch):
    """US_YIELD_10Y pulls from the shared bond_zh_us_rate call."""
    _fetch_bond_zh_us_rate.cache_clear()
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "日期": [datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)],
            "中国国债收益率2年": [2.1, 2.15],
            "中国国债收益率10年": [2.5, 2.55],
            "美国国债收益率2年": [4.0, 4.05],
            "美国国债收益率10年": [3.95, 4.0],
            "美国国债收益率30年": [4.2, 4.25],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.bond_zh_us_rate",
        lambda start_date: fake_df,
    )
    obs = c.fetch_series("US_YIELD_10Y")
    assert len(obs) == 2
    assert obs[0].value == Decimal("3.95")
    _fetch_bond_zh_us_rate.cache_clear()


def test_fetch_bond_uses_cache(monkeypatch):
    """bond_zh_us_rate is called once even across multiple yield indicators."""
    _fetch_bond_zh_us_rate.cache_clear()
    c = AKShareConnector()
    call_count = {"n": 0}

    def _fake(start_date):
        call_count["n"] += 1
        return pd.DataFrame(
            {
                "日期": [datetime(2024, 1, 2, tzinfo=UTC)],
                "中国国债收益率10年": [2.5],
                "美国国债收益率10年": [3.95],
                "美国国债收益率30年": [4.2],
            }
        )

    monkeypatch.setattr("app.connectors.akshare.ak.bond_zh_us_rate", _fake)
    c.fetch_series("US_YIELD_10Y")
    c.fetch_series("CN_YIELD_10Y")
    c.fetch_series("US_YIELD_30Y")
    assert call_count["n"] == 1  # cached
    _fetch_bond_zh_us_rate.cache_clear()
