"""Tests for BIS connector."""
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.connectors import bis as bis_module
from app.connectors.base import BaseConnector
from app.connectors.bis import BisConnector, _parse_period, _parse_sdmx_json, _to_decimal


# Realistic SDMX-JSON response from WS_DSR for Q.US.H
_FAKE_DSR = {
    "meta": {"id": "test", "prepared": "2026-07-20", "test": False, "sender": {"id": "X"}},
    "data": {
        "dataSets": [
            {
                "action": "Information",
                "series": {
                    "0:0:0": {
                        "attributes": [0, 0],
                        "observations": {
                            "0": ["7.8", 0, None, 0],
                            "1": ["7.9", 0, None, 0],
                            "2": ["", 0, None, 0],   # empty value
                            "3": ["8.0", 0, None, 0],
                        },
                    }
                },
            }
        ],
        "structure": {
            "dimensions": {
                "series": [
                    {"id": "FREQ", "keyPosition": 0, "values": [{"id": "Q", "name": "Quarterly"}]},
                    {"id": "BORROWERS_CTY", "keyPosition": 1, "values": [{"id": "US", "name": "United States"}]},
                    {"id": "DSR_BORROWERS", "keyPosition": 2, "values": [{"id": "H", "name": "Households"}]},
                ],
                "observation": [
                    {
                        "id": "TIME_PERIOD",
                        "keyPosition": 3,
                        "role": "time",
                        "values": [
                            {"id": "2024-Q1", "name": "2024-Q1"},
                            {"id": "2024-Q2", "name": "2024-Q2"},
                            {"id": "2024-Q3", "name": "2024-Q3"},
                            {"id": "2024-Q4", "name": "2024-Q4"},
                        ],
                    }
                ],
            }
        },
    },
}


_FAKE_MONTHLY = {
    "data": {
        "dataSets": [{"series": {"0:0": {"observations": {
            "0": ["5.375", 0, 0, None],
            "1": ["5.375", 0, 0, None],
        }}}}],
        "structure": {"dimensions": {
            "series": [
                {"id": "FREQ", "values": [{"id": "M"}]},
                {"id": "REF_AREA", "values": [{"id": "US"}]},
            ],
            "observation": [{
                "id": "TIME_PERIOD",
                "values": [
                    {"id": "2024-01"},
                    {"id": "2024-02"},
                ],
            }],
        }},
    }
}


def test_source_code():
    assert BisConnector.source_code == "bis"


def test_is_base_connector_subclass():
    assert issubclass(BisConnector, BaseConnector)


def test_enabled_default_true():
    assert BisConnector().enabled is True


def test_list_indicators_includes_expected():
    codes = {i.code for i in BisConnector().list_indicators()}
    assert {"BIS_FED_POLICY", "BIS_US_DSR_HH", "BIS_US_NEER", "BIS_US_REER"} <= codes


def test_series_id_encoding():
    defs = {i.code: i.source_series_id for i in BisConnector().list_indicators()}
    assert defs["BIS_FED_POLICY"] == "BIS:WS_CBPOL:M/US"
    assert defs["BIS_US_DSR_HH"] == "BIS:WS_DSR:Q/US/H"
    assert defs["BIS_US_NEER"] == "BIS:WS_EER:M/N/B/US"


def test_fetch_unknown_returns_empty():
    assert BisConnector().fetch_series("garbage") == []


def test_to_decimal_handles_edge_cases():
    assert _to_decimal("5.375") == Decimal("5.375")
    assert _to_decimal(None) is None
    assert _to_decimal("") is None
    assert _to_decimal("abc") is None


def test_parse_period_monthly():
    assert _parse_period("2025-01") == datetime(2025, 1, 1, tzinfo=UTC)
    assert _parse_period("2025-12") == datetime(2025, 12, 1, tzinfo=UTC)


def test_parse_period_quarterly():
    assert _parse_period("2024-Q1") == datetime(2024, 1, 1, tzinfo=UTC)
    assert _parse_period("2024-Q2") == datetime(2024, 4, 1, tzinfo=UTC)
    assert _parse_period("2024-Q3") == datetime(2024, 7, 1, tzinfo=UTC)
    assert _parse_period("2024-Q4") == datetime(2024, 10, 1, tzinfo=UTC)


def test_parse_period_invalid():
    assert _parse_period("invalid") is None
    assert _parse_period("") is None
    assert _parse_period("2025-Q5") is None
    assert _parse_period("2025-13") is None


def test_parse_sdmx_json_dsr():
    """Quarterly DSR payload: 4 obs, one with empty value."""
    out = _parse_sdmx_json(_FAKE_DSR)
    assert len(out) == 4
    ts0, v0 = out[0]
    assert ts0 == datetime(2024, 1, 1, tzinfo=UTC)
    assert v0 == Decimal("7.8")
    ts2, v2 = out[2]
    assert ts2 == datetime(2024, 7, 1, tzinfo=UTC)
    assert v2 is None  # empty value parsed as None


def test_parse_sdmx_json_monthly():
    out = _parse_sdmx_json(_FAKE_MONTHLY)
    assert len(out) == 2
    assert out[0] == (datetime(2024, 1, 1, tzinfo=UTC), Decimal("5.375"))


def test_parse_sdmx_json_empty():
    assert _parse_sdmx_json({"data": {"dataSets": []}}) == []
    assert _parse_sdmx_json({}) == []


def test_fetch_dsr(monkeypatch):
    monkeypatch.setattr(
        bis_module, "_fetch_sdmx",
        lambda f, d, s, e: _parse_sdmx_json(_FAKE_DSR),
    )
    obs = BisConnector().fetch_series("BIS:WS_DSR:Q/US/H")
    # 3 valid (one empty value filtered)
    assert len(obs) == 3
    assert obs[0].value == Decimal("7.8")
    assert obs[0].source_series_id == "BIS:WS_DSR:Q/US/H"


def test_fetch_filters_by_date_range(monkeypatch):
    monkeypatch.setattr(
        bis_module, "_fetch_sdmx",
        lambda f, d, s, e: _parse_sdmx_json(_FAKE_DSR),
    )
    obs = BisConnector().fetch_series(
        "BIS:WS_DSR:Q/US/H",
        start=date(2024, 4, 1),
        end=date(2024, 6, 30),
    )
    assert len(obs) == 1
    assert obs[0].value == Decimal("7.9")


def test_fetch_handles_network_error(monkeypatch):
    def _boom(f, d, s, e):
        raise RuntimeError("network")
    monkeypatch.setattr(bis_module, "_fetch_sdmx", _boom)
    assert BisConnector().fetch_series("BIS:WS_DSR:Q/US/H") == []


def test_build_url():
    url = bis_module._build_url("WS_CBPOL", ("M", "US"), date(2024, 1, 1), date(2024, 6, 30))
    assert url == (
        "https://stats.bis.org/api/v1/data/WS_CBPOL/M.US"
        "?format=sdmx-json&startPeriod=2024-01-01&endPeriod=2024-06-30"
    )


def test_build_url_no_dates():
    url = bis_module._build_url("WS_DSR", ("Q", "US", "H"), None, None)
    assert url == "https://stats.bis.org/api/v1/data/WS_DSR/Q.US.H?format=sdmx-json"
