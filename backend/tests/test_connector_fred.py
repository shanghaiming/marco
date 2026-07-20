"""Tests for FRED connector."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import respx
from httpx import Response

from app.connectors.fred import FREDConnector

FIXTURE = Path(__file__).parent / "fixtures" / "fred_cpi_observations.json"


@pytest.fixture
def fred_connector():
    return FREDConnector(api_key="test-key")


def test_fred_source_code(fred_connector):
    assert fred_connector.source_code == "fred"


def test_fred_disabled_when_no_key():
    c = FREDConnector(api_key="")
    assert c.enabled is False


@respx.mock
def test_fetch_series_normalizes_observations(fred_connector):
    payload = json.loads(FIXTURE.read_text())
    respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
        return_value=Response(200, json=payload)
    )

    obs = fred_connector.fetch_series(
        "CPIAUCSL",
        start=date(2023, 1, 1),
        end=date(2024, 1, 1),
    )
    assert len(obs) == 13
    assert obs[0].source_series_id == "CPIAUCSL"
    assert obs[0].value == Decimal("299.170")
    request = respx.calls[0].request
    assert "series_id=CPIAUCSL" in str(request.url)
    assert "api_key=test-key" in str(request.url)
    assert "file_type=json" in str(request.url)


@respx.mock
def test_fetch_series_handles_dot_value(fred_connector):
    payload = {
        "observations": [
            {"date": "2024-01-01", "value": "."},
            {"date": "2024-02-01", "value": "308.417"},
        ]
    }
    respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
        return_value=Response(200, json=payload)
    )
    obs = fred_connector.fetch_series("CPIAUCSL")
    assert len(obs) == 2
    assert obs[0].value is None
    assert obs[1].value == Decimal("308.417")


def test_list_indicators_static_set(fred_connector):
    indicators = fred_connector.list_indicators()
    codes = {i.code for i in indicators}
    assert "CPIAUCSL" in codes
    assert "FEDFUNDS" in codes
    assert "GDP" in codes
    assert "DGS10" in codes


@respx.mock
def test_fetch_series_raises_on_http_error(fred_connector):
    respx.get("https://api.stlouisfed.org/fred/series/observations").mock(
        return_value=Response(500)
    )
    import httpx

    with pytest.raises(httpx.HTTPStatusError):
        fred_connector.fetch_series("CPIAUCSL")
