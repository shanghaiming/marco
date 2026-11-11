"""Tests for Yahoo Finance connector (yfinance-backed)."""
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pandas as pd
import pytest

from app.connectors import yahoo as yahoo_module
from app.connectors.yahoo import YahooConnector


@pytest.fixture
def connector():
    return YahooConnector()


def test_source_code(connector):
    assert connector.source_code == "yahoo"


def test_list_indicators_has_indices(connector):
    codes = {i.code for i in connector.list_indicators()}
    assert "^GSPC" in codes
    assert "^IXIC" in codes
    assert "^N225" in codes
    assert "USDJPY=X" in codes


def _make_df(rows: list[tuple[str, float | None]]) -> pd.DataFrame:
    """Build a yfinance-style DataFrame with date index and Close column."""
    idx = pd.DatetimeIndex(pd.to_datetime([r[0] for r in rows]), tz="UTC")
    return pd.DataFrame({"Close": [r[1] for r in rows]}, index=idx)


def test_fetch_index_parses_close(connector):
    df = _make_df(
        [
            ("2023-01-03", 4500.5),
            ("2023-01-04", 4600.0),
            ("2023-01-05", 4550.25),
        ]
    )
    with patch.object(yahoo_module, "yt") as mock_yt:
        mock_yt.Ticker.return_value.history.return_value = df
        obs = connector.fetch_series("^GSPC", start=date(2023, 1, 1))

    assert len(obs) == 3
    assert obs[0].source_series_id == "^GSPC"
    assert obs[0].value == Decimal("4500.5")
    assert obs[2].value == Decimal("4550.25")


def test_fetch_filters_none_close(connector):
    df = _make_df(
        [
            ("2023-01-03", 100.0),
            ("2023-01-04", None),
            ("2023-01-05", float("nan")),
        ]
    )
    with patch.object(yahoo_module, "yt") as mock_yt:
        mock_yt.Ticker.return_value.history.return_value = df
        obs = connector.fetch_series("^GSPC")
    assert len(obs) == 1
    assert obs[0].value == Decimal("100.0")


def test_fetch_handles_yfinance_exception(connector):
    with patch.object(yahoo_module, "yt") as mock_yt:
        mock_yt.Ticker.return_value.history.side_effect = RuntimeError("rate limit")
        obs = connector.fetch_series("^GSPC", start=date(2023, 1, 1))
    assert obs == []


def test_fetch_handles_empty_dataframe(connector):
    with patch.object(yahoo_module, "yt") as mock_yt:
        mock_yt.Ticker.return_value.history.return_value = pd.DataFrame()
        obs = connector.fetch_series("^GSPC")
    assert obs == []
