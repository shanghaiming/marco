"""Tests for World Bank connector."""
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.connectors import worldbank as wb_module
from app.connectors.base import BaseConnector
from app.connectors.worldbank import WorldBankConnector, _parse_year, _to_decimal


_FAKE_PAYLOAD = [
    {"page": 1, "pages": 1, "per_page": 1000, "total": 4, "lastupdated": "2026-07-13"},
    [
        {"indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
         "country": {"id": "CN", "value": "China"}, "countryiso3code": "CHN",
         "date": "2023", "value": 18270356654533.2, "unit": "", "obs_status": "", "decimal": 0},
        {"indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
         "country": {"id": "CN", "value": "China"}, "countryiso3code": "CHN",
         "date": "2022", "value": 18316765021690.2, "unit": "", "obs_status": "", "decimal": 0},
        {"indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
         "country": {"id": "CN", "value": "China"}, "countryiso3code": "CHN",
         "date": "2021", "value": None, "unit": "", "obs_status": "", "decimal": 0},
        {"indicator": {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"},
         "country": {"id": "CN", "value": "China"}, "countryiso3code": "CHN",
         "date": "XXXX", "value": 12345.0, "unit": "", "obs_status": "", "decimal": 0},
    ],
]


def test_source_code():
    assert WorldBankConnector.source_code == "worldbank"


def test_is_base_connector_subclass():
    assert issubclass(WorldBankConnector, BaseConnector)


def test_enabled_default_true():
    assert WorldBankConnector().enabled is True


def test_list_indicators_includes_expected():
    codes = {i.code for i in WorldBankConnector().list_indicators()}
    assert {"CN_GDP_USD", "US_GDP_USD", "JP_GDP_USD", "DE_GDP_USD", "GB_GDP_USD"} <= codes


def test_series_id_encoding():
    defs = {i.code: i.source_series_id for i in WorldBankConnector().list_indicators()}
    assert defs["CN_GDP_USD"] == "WB:CN:NY.GDP.MKTP.CD"
    assert defs["US_UNEMPLOYMENT"] == "WB:US:SL.UEM.TOTL.ZS"


def test_fetch_unknown_returns_empty():
    assert WorldBankConnector().fetch_series("garbage") == []


def test_to_decimal_handles_edge_cases():
    assert _to_decimal("18270") == Decimal("18270")
    assert _to_decimal(None) is None
    assert _to_decimal("abc") is None


def test_parse_year():
    assert _parse_year("2023") == datetime(2023, 1, 1, tzinfo=UTC)
    assert _parse_year("invalid") is None
    assert _parse_year("") is None
    assert _parse_year("2023-01") is None  # not a year


def test_fetch_gdp_cn(monkeypatch):
    monkeypatch.setattr(wb_module, "_fetch_indicator",
                       lambda c, k, s, e: _FAKE_PAYLOAD[1])
    obs = WorldBankConnector().fetch_series("WB:CN:NY.GDP.MKTP.CD")
    # 2023 and 2022 are valid; 2021 has None value; "XXXX" is invalid year.
    assert len(obs) == 2
    assert obs[0].value == Decimal("18270356654533.2")
    assert obs[0].timestamp == datetime(2023, 1, 1, tzinfo=UTC)
    assert obs[0].source_series_id == "WB:CN:NY.GDP.MKTP.CD"


def test_date_range_filter(monkeypatch):
    monkeypatch.setattr(wb_module, "_fetch_indicator",
                       lambda c, k, s, e: _FAKE_PAYLOAD[1])
    obs = WorldBankConnector().fetch_series(
        "WB:CN:NY.GDP.MKTP.CD",
        start=date(2022, 1, 1),
        end=date(2022, 12, 31),
    )
    assert len(obs) == 1
    assert obs[0].value == Decimal("18316765021690.2")


def test_fetch_handles_network_error(monkeypatch):
    def _boom(c, k, s, e):
        raise RuntimeError("network")
    monkeypatch.setattr(wb_module, "_fetch_indicator", _boom)
    assert WorldBankConnector().fetch_series("WB:CN:NY.GDP.MKTP.CD") == []


def test_build_url():
    url = wb_module._build_url("CN", "NY.GDP.MKTP.CD", 2020, 2023)
    assert url == (
        "https://api.worldbank.org/v2/country/CN/indicator/NY.GDP.MKTP.CD"
        "?format=json&date=2020%3A2023&per_page=1000"
    )


def test_passes_year_window(monkeypatch):
    captured = {}

    def _spy(c, k, s, e):
        captured.update(country=c, code=k, start=s, end=e)
        return _FAKE_PAYLOAD[1]

    monkeypatch.setattr(wb_module, "_fetch_indicator", _spy)
    WorldBankConnector().fetch_series(
        "WB:CN:NY.GDP.MKTP.CD",
        start=date(2010, 6, 15),
        end=date(2024, 12, 31),
    )
    assert captured == {"country": "CN", "code": "NY.GDP.MKTP.CD", "start": 2010, "end": 2024}


def test_fetch_dedupes_within_year(monkeypatch):
    """Each observation is unique by (series, timestamp); WB only returns one per year."""
    payload = [
        {"date": "2023", "value": 1.0},
        {"date": "2023", "value": 2.0},  # would be duplicate; WB doesn't return dupes in practice
    ]
    monkeypatch.setattr(wb_module, "_fetch_indicator", lambda c, k, s, e: payload)
    obs = WorldBankConnector().fetch_series("WB:CN:NY.GDP.MKTP.CD")
    assert len(obs) == 2  # both pass through; dedup is ingestion's job
