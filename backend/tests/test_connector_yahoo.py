"""Tests for Yahoo Finance connector."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import respx
from httpx import Response

from app.connectors.yahoo import YahooConnector

FIXTURE = Path(__file__).parent / "fixtures" / "yahoo_spx.json"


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


@respx.mock
def test_fetch_index(connector):
    payload = json.loads(FIXTURE.read_text())
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC").mock(
        return_value=Response(200, json=payload)
    )

    obs = connector.fetch_series("^GSPC", start=date(2023, 1, 1))
    assert len(obs) == 3
    assert obs[0].source_series_id == "^GSPC"
    assert obs[0].value == Decimal("4500.5")


@respx.mock
def test_fetch_filters_none_close(connector):
    payload = {
        "chart": {
            "result": [
                {
                    "timestamp": [1700000000, 1700086400],
                    "indicators": {"quote": [{"close": [100.0, None]}]},
                }
            ],
            "error": None,
        }
    }
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC").mock(
        return_value=Response(200, json=payload)
    )
    obs = connector.fetch_series("^GSPC")
    assert len(obs) == 1
    assert obs[0].value == Decimal("100.0")


@respx.mock
def test_fetch_raises_on_error_field(connector):
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC").mock(
        return_value=Response(200, json={"chart": {"result": None, "error": "Rate limit"}})
    )
    with pytest.raises(RuntimeError, match="Yahoo"):
        connector.fetch_series("^GSPC")


@respx.mock
def test_fetch_raises_on_http_error(connector):
    respx.get("https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC").mock(
        return_value=Response(404)
    )
    with pytest.raises(Exception):
        connector.fetch_series("^GSPC")
