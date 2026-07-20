"""Tests for OECD connector — SDMX 3.0 JSON parser + fetch wiring."""
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.connectors import oecd as oecd_module
from app.connectors.base import BaseConnector
from app.connectors.oecd import (
    OecdConnector,
    _build_url,
    _parse_period,
    _parse_sdmx3_json,
    _to_decimal,
)


# SDMX 3.0 JSON differs from 2.1: structures is a LIST, dataset has 'series' as dict.
_FAKE_MEI_MONTHLY = {
    "meta": {"id": "test", "prepared": "2026-07-20T00:00:00Z"},
    "data": {
        "dataSets": [
            {
                "action": "Information",
                "series": {
                    "0:0:0:0": {
                        "attributes": [],
                        "annotations": [],
                        "observations": {
                            "0": [3.2, 0, 0, 0, None],
                            "1": [3.4, 0, 0, 0, None],
                            "2": ["", 0, 0, 0, None],   # empty value -> None
                            "3": [3.5, 0, 0, 0, None],
                        },
                    }
                },
            }
        ],
        "structures": [
            {
                "name": "MEI",
                "dimensions": {
                    "series": [
                        {"id": "LOCATION", "values": [{"id": "USA", "name": "United States"}]},
                        {"id": "SUBJECT", "values": [{"id": "CPGRLE01"}]},
                        {"id": "MEASURE", "values": [{"id": "GY"}]},
                        {"id": "FREQUENCY", "values": [{"id": "M"}]},
                    ],
                    "observation": [
                        {
                            "id": "TIME_PERIOD",
                            "role": "time",
                            "values": [
                                {"id": "2024-01"},
                                {"id": "2024-02"},
                                {"id": "2024-03"},
                                {"id": "2024-04"},
                            ],
                        }
                    ],
                },
            }
        ],
    },
}


_FAKE_QUARTERLY = {
    "data": {
        "dataSets": [{"series": {"0:0:0:0": {"observations": {
            "0": ["100.5", 0],
            "1": ["101.2", 0],
        }}}}],
        "structures": [{
            "dimensions": {
                "series": [{"id": "LOCATION"}, {"id": "SUBJECT"},
                           {"id": "MEASURE"}, {"id": "FREQUENCY"}],
                "observation": [{
                    "id": "TIME_PERIOD",
                    "values": [{"id": "2024-Q1"}, {"id": "2024-Q2"}],
                }],
            }
        }],
    }
}


def test_source_code():
    assert OecdConnector.source_code == "oecd"


def test_is_base_connector_subclass():
    assert issubclass(OecdConnector, BaseConnector)


def test_enabled_default_true():
    assert OecdConnector().enabled is True


def test_list_indicators_nonempty():
    defs = OecdConnector().list_indicators()
    assert len(defs) >= 10
    codes = {d.code for d in defs}
    assert "OECD_US_CORE_CPI_YOY" in codes
    assert "OECD_DE_UNEMP" in codes
    assert "OECD_US_IP" in codes


def test_series_id_format():
    defs = {i.code: i.source_series_id for i in OecdConnector().list_indicators()}
    assert defs["OECD_US_CORE_CPI_YOY"] == "OECD:DF_MEI:USA/CPGRLE01/GY/M"
    assert defs["OECD_US_UNEMP"] == "OECD:DF_MEI:USA/LRUNTTTT/ST/M"


def test_to_decimal():
    assert _to_decimal("3.2") == Decimal("3.2")
    assert _to_decimal(3.4) == Decimal("3.4")
    assert _to_decimal(None) is None
    assert _to_decimal("") is None
    assert _to_decimal("abc") is None


def test_parse_period_year():
    assert _parse_period("2024") == datetime(2024, 1, 1, tzinfo=UTC)


def test_parse_period_monthly():
    assert _parse_period("2024-03") == datetime(2024, 3, 1, tzinfo=UTC)


def test_parse_period_quarterly():
    assert _parse_period("2024-Q2") == datetime(2024, 4, 1, tzinfo=UTC)
    assert _parse_period("2024-Q4") == datetime(2024, 10, 1, tzinfo=UTC)


def test_parse_period_invalid():
    assert _parse_period("nonsense") is None
    assert _parse_period("") is None
    assert _parse_period("2024-13") is None
    assert _parse_period("2024-Q5") is None


def test_parse_sdmx3_monthly():
    out = _parse_sdmx3_json(_FAKE_MEI_MONTHLY)
    # 4 obs, one with empty value (kept as None so caller can filter)
    assert len(out) == 4
    assert out[0] == (datetime(2024, 1, 1, tzinfo=UTC), Decimal("3.2"))
    assert out[2] == (datetime(2024, 3, 1, tzinfo=UTC), None)


def test_parse_sdmx3_quarterly():
    out = _parse_sdmx3_json(_FAKE_QUARTERLY)
    assert len(out) == 2
    assert out[0] == (datetime(2024, 1, 1, tzinfo=UTC), Decimal("100.5"))


def test_parse_sdmx3_empty():
    assert _parse_sdmx3_json({}) == []
    assert _parse_sdmx3_json({"data": {"dataSets": []}}) == []
    assert _parse_sdmx3_json({"data": {"dataSets": [{}], "structures": [{}]}}) == []


def test_build_url():
    url = _build_url("USA", "CPGRLE01", "GY", "M", "2024-01-01", "2024-06-30")
    assert url == (
        "https://sdmx.oecd.org/archive/rest/data/OECD,DF_MEI,1.0/USA.CPGRLE01.GY.M"
        "?format=jsondata&startPeriod=2024-01-01&endPeriod=2024-06-30"
    )


def test_build_url_no_dates():
    url = _build_url("DEU", "LRUNTTTT", "ST", "M", None, None)
    assert url == (
        "https://sdmx.oecd.org/archive/rest/data/OECD,DF_MEI,1.0/DEU.LRUNTTTT.ST.M"
        "?format=jsondata"
    )


def test_fetch_series_with_mock(monkeypatch):
    monkeypatch.setattr(
        oecd_module, "_fetch_sdmx",
        lambda c, s, m, f, sk, ek: _parse_sdmx3_json(_FAKE_MEI_MONTHLY),
    )
    obs = OecdConnector().fetch_series("OECD:DF_MEI:USA/CPGRLE01/GY/M")
    # Empty-value observation filtered out -> 3 valid
    assert len(obs) == 3
    assert obs[0].value == Decimal("3.2")
    assert obs[0].source_series_id == "OECD:DF_MEI:USA/CPGRLE01/GY/M"


def test_fetch_filters_by_date_range(monkeypatch):
    monkeypatch.setattr(
        oecd_module, "_fetch_sdmx",
        lambda c, s, m, f, sk, ek: _parse_sdmx3_json(_FAKE_MEI_MONTHLY),
    )
    # Window selects only 2024-02 (the 3.4 obs); 2024-03 is empty and would
    # have been filtered anyway.
    obs = OecdConnector().fetch_series(
        "OECD:DF_MEI:USA/CPGRLE01/GY/M",
        start=date(2024, 2, 1),
        end=date(2024, 2, 28),
    )
    assert len(obs) == 1
    assert obs[0].value == Decimal("3.4")


def test_fetch_bad_series_id():
    assert OecdConnector().fetch_series("garbage") == []


def test_fetch_unknown_flow_returns_empty():
    assert OecdConnector().fetch_series("OECD:DF_OTHER:USA/X/Y/M") == []


def test_fetch_bad_dims():
    assert OecdConnector().fetch_series("OECD:DF_MEI:bad-dims") == []


def test_fetch_handles_network_error(monkeypatch):
    def _boom(*a, **kw):
        raise RuntimeError("network")
    monkeypatch.setattr(oecd_module, "_fetch_sdmx", _boom)
    assert OecdConnector().fetch_series("OECD:DF_MEI:USA/CPGRLE01/GY/M") == []


@pytest.mark.live
def test_live_oecd_smoke():
    """Smoke test against live OECD API. Skipped unless --live flag."""
    # This test hits the real OECD endpoint once. Mark it as 'live' so it
    # can be filtered out in CI by default; run manually to confirm wiring.
    obs = OecdConnector().fetch_series(
        "OECD:DF_MEI:USA/CPALTT01/GY/A",
        start=date(2020, 1, 1),
        end=date(2024, 12, 31),
    )
    assert len(obs) > 0
    # All observations should have non-None timestamps and values
    assert all(o.timestamp is not None for o in obs)
    assert any(o.value is not None for o in obs)
