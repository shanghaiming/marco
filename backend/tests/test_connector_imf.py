"""Tests for IMF connector."""
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.connectors import imf as imf_module
from app.connectors.base import BaseConnector
from app.connectors.imf import ImfConnector, _parse_month, _parse_series_by_indicator, _to_decimal


_FAKE_XML = """<?xml version="1.0"?>
<message:StructureSpecificData xmlns:ss="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/data/structurespecific">
  <message:DataSet>
    <Series COUNTRY="G001" INDICATOR="PGOLD" DATA_TRANSFORMATION="USD" FREQUENCY="M" SCALE="0">
      <Obs TIME_PERIOD="2025-M01" OBS_VALUE="2707.46"/>
      <Obs TIME_PERIOD="2025-M02" OBS_VALUE="2820.00"/>
      <Obs TIME_PERIOD="2025-M03" OBS_VALUE=""/>
    </Series>
    <Series COUNTRY="G001" INDICATOR="PGOLD" DATA_TRANSFORMATION="INDEX" FREQUENCY="M" SCALE="0">
      <Obs TIME_PERIOD="2025-M01" OBS_VALUE="216.88"/>
    </Series>
    <Series COUNTRY="G001" INDICATOR="PSILVER" DATA_TRANSFORMATION="USD" FREQUENCY="M" SCALE="0">
      <Obs TIME_PERIOD="2025-M01" OBS_VALUE="30.30"/>
    </Series>
    <Series COUNTRY="G001" INDICATOR="POILBRE" DATA_TRANSFORMATION="USD" FREQUENCY="Q" SCALE="0">
      <Obs TIME_PERIOD="2025-Q1" OBS_VALUE="999"/>
    </Series>
  </message:DataSet>
</message:StructureSpecificData>"""


def test_source_code():
    assert ImfConnector.source_code == "imf"


def test_is_base_connector_subclass():
    assert issubclass(ImfConnector, BaseConnector)


def test_enabled_default_true():
    assert ImfConnector().enabled is True


def test_list_indicators_includes_expected():
    codes = {i.code for i in ImfConnector().list_indicators()}
    assert {
        "IMF_GOLD",
        "IMF_SILVER",
        "IMF_COPPER",
        "IMF_BRENT",
        "IMF_WTI",
        "IMF_ALUMINUM",
    } <= codes


def test_series_id_encoding():
    """series_id is encoded as 'flow:indicator'."""
    defs = {i.code: i.source_series_id for i in ImfConnector().list_indicators()}
    assert defs["IMF_GOLD"] == "PCPS:PGOLD"
    assert defs["IMF_BRENT"] == "PCPS:POILBRE"


def test_fetch_unknown_returns_empty():
    assert ImfConnector().fetch_series("UNKNOWN") == []


def test_to_decimal_handles_edge_cases():
    assert _to_decimal("2707.46") == Decimal("2707.46")
    assert _to_decimal(None) is None
    assert _to_decimal("") is None
    assert _to_decimal("abc") is None


def test_parse_month():
    assert _parse_month("2025-M01") == datetime(2025, 1, 1, tzinfo=UTC)
    assert _parse_month("2025-M12") == datetime(2025, 12, 1, tzinfo=UTC)
    assert _parse_month("invalid") is None
    assert _parse_month("") is None
    assert _parse_month("2025-13") is None  # bad month


def test_parse_series_by_indicator_filters():
    """Only FREQUENCY=M and DATA_TRANSFORMATION=USD series are returned."""
    out = _parse_series_by_indicator(_FAKE_XML)
    assert "PGOLD" in out
    assert "PSILVER" in out
    # 2 valid gold obs (third has empty value)
    assert len(out["PGOLD"]) == 2
    assert out["PGOLD"][0] == (datetime(2025, 1, 1, tzinfo=UTC), Decimal("2707.46"))
    assert out["PGOLD"][1] == (datetime(2025, 2, 1, tzinfo=UTC), Decimal("2820.00"))
    assert len(out["PSILVER"]) == 1


def test_parse_series_ignores_non_monthly():
    out = _parse_series_by_indicator(_FAKE_XML)
    # POILBRE in the fake XML is FREQUENCY=Q — should not appear
    assert "POILBRE" not in out


def test_parse_series_ignores_non_usd():
    out = _parse_series_by_indicator(_FAKE_XML)
    # The second PGOLD series is DATA_TRANSFORMATION=INDEX, not USD
    # so only the USD entries (2) are counted, not the INDEX entry.
    assert all(len(v) <= 2 for v in out.values())


def test_fetch_gold(monkeypatch):
    monkeypatch.setattr(imf_module, "_fetch_pcps_xml", lambda s, e: _FAKE_XML)
    obs = ImfConnector().fetch_series("PCPS:PGOLD")
    assert len(obs) == 2
    assert obs[0].value == Decimal("2707.46")
    assert obs[0].timestamp == datetime(2025, 1, 1, tzinfo=UTC)
    assert obs[0].source_series_id == "PCPS:PGOLD"


def test_date_range_filter(monkeypatch):
    monkeypatch.setattr(imf_module, "_fetch_pcps_xml", lambda s, e: _FAKE_XML)
    obs = ImfConnector().fetch_series(
        "PCPS:PGOLD",
        start=date(2025, 2, 1),
        end=date(2025, 2, 28),
    )
    assert len(obs) == 1
    assert obs[0].value == Decimal("2820.00")


def test_fetch_handles_network_error(monkeypatch):
    def _boom(s, e):
        raise RuntimeError("network")

    monkeypatch.setattr(imf_module, "_fetch_pcps_xml", _boom)
    assert ImfConnector().fetch_series("PCPS:PGOLD") == []


def test_build_url_with_dates():
    url = imf_module._build_url(date(2024, 1, 1), date(2024, 6, 30))
    assert url == (
        "https://api.imf.org/external/sdmx/2.1/data/PCPS/"
        "?startPeriod=2024-01&endPeriod=2024-06"
    )


def test_build_url_without_dates():
    url = imf_module._build_url(None, None)
    assert url == "https://api.imf.org/external/sdmx/2.1/data/PCPS/"
