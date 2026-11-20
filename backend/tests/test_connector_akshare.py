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
    """CPI YoY now uses jin10 schema: 商品 | 日期 | 今值 | 预测值 | 前值."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "商品": ["中国CPI年率报告"] * 3,
            "日期": [
                datetime(2024, 1, 1, tzinfo=UTC),
                datetime(2024, 2, 1, tzinfo=UTC),
                datetime(2024, 3, 1, tzinfo=UTC),
            ],
            "今值": [0.9, 0.7, 0.1],
            "预测值": [None, None, None],
            "前值": [None, 0.9, 0.7],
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


# ---------------------------------------------------------------------------
# Extended CN macro indicators (jin10/eastmoney via akshare)
# ---------------------------------------------------------------------------
def _fake_jin10_df(values):
    """Build a DataFrame matching jin10 schema: 商品 | 日期 | 今值 | 预测值 | 前值."""
    return pd.DataFrame(
        {
            "商品": ["test"] * len(values),
            "日期": [datetime(2024, m, 1, tzinfo=UTC) for m, _ in values],
            "今值": [v for _, v in values],
            "预测值": [None] * len(values),
            "前值": [None] * len(values),
        }
    )


def test_list_indicators_has_extended_cn_macro():
    c = AKShareConnector()
    codes = {i.code for i in c.list_indicators()}
    assert {
        "CN_IP_YOY",
        "CN_EXPORTS_YOY_USD",
        "CN_IMPORTS_YOY_USD",
        "CN_TRADE_BALANCE_USD",
        "CN_M2_YOY",
        "CN_PMI_NON_MANUFACTURING",
        "CN_FX_RESERVES",
        "CN_LPR_1Y",
    } <= codes


def test_fetch_cn_ip_yoy_via_jin10(monkeypatch):
    """CN_IP_YOY pulls from macro_china_industrial_production_yoy."""
    c = AKShareConnector()
    fake_df = _fake_jin10_df([(1, 6.8), (2, 7.0), (3, 4.5)])
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_industrial_production_yoy",
        lambda: fake_df,
    )
    obs = c.fetch_series("CN_IP_YOY")
    assert len(obs) == 3
    assert obs[0].value == Decimal("6.8")
    assert obs[0].source_series_id == "CN_IP_YOY"
    assert obs[1].value == Decimal("7.0")


def test_fetch_cn_exports_yoy_filters_nan(monkeypatch):
    """jin10 returns NaN for recent unreleased months — adapter should skip them."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "商品": ["x", "x", "x"],
            "日期": [
                datetime(2024, 1, 1, tzinfo=UTC),
                datetime(2024, 2, 1, tzinfo=UTC),
                datetime(2024, 3, 1, tzinfo=UTC),
            ],
            "今值": [7.5, float("nan"), 8.1],
            "预测值": [None, None, None],
            "前值": [None, None, None],
        }
    )
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_exports_yoy", lambda: fake_df
    )
    obs = c.fetch_series("CN_EXPORTS_YOY_USD")
    assert len(obs) == 2
    assert obs[0].value == Decimal("7.5")
    assert obs[1].value == Decimal("8.1")


def test_fetch_cn_lpr_1y_via_eastmoney(monkeypatch):
    """CN_LPR_1Y uses eastmoney schema with TRADE_DATE and LPR1Y columns."""
    c = AKShareConnector()
    fake_df = pd.DataFrame(
        {
            "TRADE_DATE": [
                datetime(2024, 1, 22, tzinfo=UTC),
                datetime(2024, 2, 20, tzinfo=UTC),
            ],
            "LPR1Y": [3.45, 3.45],
            "LPR5Y": [3.95, 3.95],
        }
    )
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_lpr", lambda: fake_df)
    obs = c.fetch_series("CN_LPR_1Y")
    assert len(obs) == 2
    assert obs[0].value == Decimal("3.45")
    assert obs[0].timestamp == datetime(2024, 1, 22, tzinfo=UTC)


def test_fetch_cn_money_supply_m2_m1(monkeypatch):
    """M2/M1 走东财 money_supply 表（金十源 2025-08 停更，v26 审计切换）。"""
    import pandas as pd

    c = AKShareConnector()
    fake_df = pd.DataFrame({
        "月份": ["2026年09月份", "2026年10月份", "坏行"],
        "货币和准货币(M2)-同比增长": ["7.2", "7.1", None],
        "货币(M1)-同比增长": ["3.2", "4.4", None],
    })
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_money_supply", lambda: fake_df)
    obs = c.fetch_series("CN_M2_YOY")
    assert [(o.timestamp.month, o.value) for o in obs] == [(9, Decimal("7.2")), (10, Decimal("7.1"))]
    obs1 = c.fetch_series("CN_M1_YOY")
    assert [(o.timestamp.month, o.value) for o in obs1] == [(9, Decimal("3.2")), (10, Decimal("4.4"))]


def test_fetch_cn_fx_reserves_jin10(monkeypatch):
    """FX reserves via jin10 returns balance in billion USD."""
    c = AKShareConnector()
    fake_df = _fake_jin10_df([(1, 32193), (2, 32258)])
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_fx_reserves_yearly", lambda: fake_df
    )
    obs = c.fetch_series("CN_FX_RESERVES")
    assert len(obs) == 2
    assert obs[0].value == Decimal("32193")


def test_fetch_cn_pmi_non_manufacturing(monkeypatch):
    """Non-manufacturing PMI via jin10 — index value around 50-55."""
    c = AKShareConnector()
    fake_df = _fake_jin10_df([(1, 50.3), (2, 51.5)])
    monkeypatch.setattr("app.connectors.akshare.ak.macro_china_non_man_pmi", lambda: fake_df)
    obs = c.fetch_series("CN_PMI_NON_MANUFACTURING")
    assert len(obs) == 2
    assert obs[0].value == Decimal("50.3")


def test_fetch_cn_trade_balance_jin10(monkeypatch):
    """Trade balance via jin10 — billion USD."""
    c = AKShareConnector()
    fake_df = _fake_jin10_df([(1, 75.3), (2, 98.2)])
    monkeypatch.setattr(
        "app.connectors.akshare.ak.macro_china_trade_balance", lambda: fake_df
    )
    obs = c.fetch_series("CN_TRADE_BALANCE_USD")
    assert len(obs) == 2
    assert obs[0].value == Decimal("75.3")


def test_fetch_extended_unknown_returns_empty():
    """Unknown series still returns empty list."""
    c = AKShareConnector()
    assert c.fetch_series("CN_FOO_BAR") == []
