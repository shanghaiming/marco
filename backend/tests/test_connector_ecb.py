"""Tests for ECB connector (European Central Bank Data Portal)."""
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.connectors import ecb as ecb_module
from app.connectors.base import BaseConnector
from app.connectors.ecb import EcbConnector


def _fake_csv(rows: list[dict[str, str]]) -> str:
    """Build a minimal ECB CSV response."""
    import csv as csv_mod
    import io

    fieldnames = ["KEY", "FREQ", "TIME_PERIOD", "OBS_VALUE", "OTHER"]
    buf = io.StringIO()
    writer = csv_mod.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow({**r, **{k: "" for k in fieldnames if k not in r}})
    return buf.getvalue()


def test_source_code():
    assert EcbConnector.source_code == "ecb"


def test_is_base_connector_subclass():
    assert issubclass(EcbConnector, BaseConnector)


def test_enabled_default_true():
    assert EcbConnector().enabled is True


def test_list_indicators_includes_expected():
    codes = {i.code for i in EcbConnector().list_indicators()}
    assert {
        "ECB_MRO",
        "ECB_DEPOSIT_FACILITY",
        "ECB_MARGINAL_LENDING",
        "EURUSD",
        "EURJPY",
        "EURGBP",
        "EURCNY",
        "EURCHF",
        "EA_HICP_YOY",
        "EA_HICP_INDEX",
    } <= codes


def test_source_series_id_is_full_key():
    """The connector uses ECB's full SDMX key as source_series_id."""
    defs = {i.code: i.source_series_id for i in EcbConnector().list_indicators()}
    assert defs["ECB_MRO"] == "FM/D.U2.EUR.4F.KR.MRR_FR.LEV"
    assert defs["EURUSD"] == "EXR/D.USD.EUR.SP00.A"


def test_fetch_unknown_returns_empty():
    c = EcbConnector()
    assert c.fetch_series("UNKNOWN/KEY") == []


def test_fetch_mro_rate(monkeypatch):
    fake_rows = [
        {"TIME_PERIOD": "2026-07-18", "OBS_VALUE": "2.4"},
        {"TIME_PERIOD": "2026-07-19", "OBS_VALUE": "2.4"},
        {"TIME_PERIOD": "2026-07-20", "OBS_VALUE": "2.4"},
    ]
    captured = {}

    def _fake_fetch(url):
        captured["url"] = url
        return fake_rows

    monkeypatch.setattr(EcbConnector, "_fetch_csv", staticmethod(_fake_fetch))
    obs = EcbConnector().fetch_series("FM/D.U2.EUR.4F.KR.MRR_FR.LEV")
    assert len(obs) == 3
    assert obs[0].value == Decimal("2.4")
    assert obs[0].timestamp == datetime(2026, 7, 18, tzinfo=UTC)
    assert obs[0].source_series_id == "FM/D.U2.EUR.4F.KR.MRR_FR.LEV"
    # URL contains the csvdata format
    assert "format=csvdata" in captured["url"]


def test_fetch_eurusd_daily(monkeypatch):
    fake_rows = [
        {"TIME_PERIOD": "2026-07-17", "OBS_VALUE": "1.0892"},
        {"TIME_PERIOD": "2026-07-18", "OBS_VALUE": "1.0901"},
    ]
    monkeypatch.setattr(
        EcbConnector, "_fetch_csv", staticmethod(lambda url: fake_rows)
    )
    obs = EcbConnector().fetch_series("EXR/D.USD.EUR.SP00.A")
    assert len(obs) == 2
    assert obs[1].value == Decimal("1.0901")


def test_fetch_hicp_monthly(monkeypatch):
    fake_rows = [
        {"TIME_PERIOD": "2026-05", "OBS_VALUE": "2.1"},
        {"TIME_PERIOD": "2026-06", "OBS_VALUE": "2.0"},
    ]
    monkeypatch.setattr(
        EcbConnector, "_fetch_csv", staticmethod(lambda url: fake_rows)
    )
    obs = EcbConnector().fetch_series("ICP/M.U2.N.000000.4.ANR")
    assert len(obs) == 2
    assert obs[0].timestamp == datetime(2026, 5, 1, tzinfo=UTC)
    assert obs[1].timestamp == datetime(2026, 6, 1, tzinfo=UTC)


def test_date_range_filter(monkeypatch):
    fake_rows = [
        {"TIME_PERIOD": "2026-07-15", "OBS_VALUE": "1.08"},
        {"TIME_PERIOD": "2026-07-17", "OBS_VALUE": "1.089"},
        {"TIME_PERIOD": "2026-07-20", "OBS_VALUE": "1.095"},
    ]
    monkeypatch.setattr(
        EcbConnector, "_fetch_csv", staticmethod(lambda url: fake_rows)
    )
    obs = EcbConnector().fetch_series(
        "EXR/D.USD.EUR.SP00.A",
        start=date(2026, 7, 17),
        end=date(2026, 7, 18),
    )
    assert len(obs) == 1
    assert obs[0].value == Decimal("1.089")


def test_build_url_passes_start_end():
    url = EcbConnector._build_url(
        "EXR/D.USD.EUR.SP00.A",
        start=date(2024, 1, 1),
        end=date(2024, 12, 31),
    )
    assert url == (
        "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"
        "?format=csvdata&startPeriod=2024-01-01&endPeriod=2024-12-31"
    )


def test_build_url_omits_when_no_dates():
    url = EcbConnector._build_url("EXR/D.USD.EUR.SP00.A", start=None, end=None)
    assert url == (
        "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A?format=csvdata"
    )


def test_detect_freq():
    assert EcbConnector._detect_freq("FM/D.U2.EUR.4F.KR.MRR_FR.LEV") == "D"
    assert EcbConnector._detect_freq("ICP/M.U2.N.000000.4.ANR") == "M"
    assert EcbConnector._detect_freq("EXR/D.USD.EUR.SP00.A") == "D"
    assert EcbConnector._detect_freq("GARBAGE") == "D"  # fallback


def test_parse_period():
    from app.connectors.ecb import _parse_period

    assert _parse_period("2026-07-17", "D") == datetime(2026, 7, 17, tzinfo=UTC)
    assert _parse_period("2026-06", "M") == datetime(2026, 6, 1, tzinfo=UTC)
    assert _parse_period("2026-Q2", "Q") == datetime(2026, 4, 1, tzinfo=UTC)
    assert _parse_period("2026", "A") == datetime(2026, 1, 1, tzinfo=UTC)
    assert _parse_period("", "D") is None
    assert _parse_period("invalid", "D") is None


def test_to_decimal_handles_edge_cases():
    from app.connectors.ecb import _to_decimal

    assert _to_decimal("1.0892") == Decimal("1.0892")
    assert _to_decimal("2.4") == Decimal("2.4")
    assert _to_decimal(None) is None
    assert _to_decimal("") is None
    assert _to_decimal("NaN") is None
    assert _to_decimal("abc") is None


def test_fetch_filters_rows_with_no_value(monkeypatch):
    """Rows with missing OBS_VALUE should be skipped."""
    fake_rows = [
        {"TIME_PERIOD": "2026-07-17", "OBS_VALUE": "1.08"},
        {"TIME_PERIOD": "2026-07-18", "OBS_VALUE": ""},  # filtered
        {"TIME_PERIOD": "2026-07-19", "OBS_VALUE": "1.09"},
        {"TIME_PERIOD": "", "OBS_VALUE": "1.10"},  # filtered (no date)
    ]
    monkeypatch.setattr(
        EcbConnector, "_fetch_csv", staticmethod(lambda url: fake_rows)
    )
    obs = EcbConnector().fetch_series("EXR/D.USD.EUR.SP00.A")
    assert len(obs) == 2
    assert [o.value for o in obs] == [Decimal("1.08"), Decimal("1.09")]


def test_fetch_handles_network_error(monkeypatch):
    def _boom(url):
        raise RuntimeError("network")

    monkeypatch.setattr(EcbConnector, "_fetch_csv", staticmethod(_boom))
    assert EcbConnector().fetch_series("EXR/D.USD.EUR.SP00.A") == []


def test_fetch_csv_parses_response(monkeypatch):
    """End-to-end: ensure CSV parsing yields dicts."""
    csv_text = _fake_csv([{"KEY": "X", "FREQ": "D", "TIME_PERIOD": "2026-07-17", "OBS_VALUE": "1.08"}])

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self):
            return csv_text.encode("utf-8")

    monkeypatch.setattr(
        ecb_module, "urlopen", lambda req, timeout: _FakeResp()
    )
    rows = EcbConnector._fetch_csv("https://example.com/test")
    assert len(rows) == 1
    assert rows[0]["OBS_VALUE"] == "1.08"
