"""Tests for AKShare connector."""
from datetime import UTC, datetime
from decimal import Decimal

import pandas as pd

from app.connectors.akshare import AKShareConnector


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
