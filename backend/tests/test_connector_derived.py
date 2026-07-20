"""Tests for the derived connector."""
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import patch

import pytest

from app.connectors.base import BaseConnector
from app.connectors import derived as derived_module
from app.connectors.derived import (
    DerivedConnector,
    _join_by_date,
    _join_by_month,
    _diff,
    _sum,
)
from app.connectors.base import Observation


def test_source_code():
    assert DerivedConnector.source_code == "derived"


def test_is_base_connector_subclass():
    assert issubclass(DerivedConnector, BaseConnector)


def test_enabled_default_true():
    assert DerivedConnector().enabled is True


def test_list_indicators_includes_expected():
    codes = {i.code for i in DerivedConnector().list_indicators()}
    assert {
        "US_2Y10Y_SPREAD",
        "US_10Y_REAL",
        "US_30Y10Y_SPREAD",
        "FED_ECB_DIFF",
        "FED_BOJ_DIFF",
    } <= codes


def test_unknown_series_returns_empty():
    assert DerivedConnector().fetch_series("UNKNOWN_DERIVED") == []


def test_diff():
    rows = [
        (date(2026, 1, 1), Decimal("4.5"), Decimal("4.0")),
        (date(2026, 1, 2), Decimal("4.6"), Decimal("4.1")),
    ]
    out = _diff(rows)
    assert out == [
        (date(2026, 1, 1), Decimal("0.5")),
        (date(2026, 1, 2), Decimal("0.5")),
    ]


def test_sum():
    rows = [
        (date(2026, 1, 1), Decimal("1.5"), Decimal("2.0")),
    ]
    assert _sum(rows) == [(date(2026, 1, 1), Decimal("3.5"))]


def test_join_by_date_inner_join():
    left = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("1.0")),
        (datetime(2026, 1, 2, tzinfo=UTC), Decimal("2.0")),
        (datetime(2026, 1, 3, tzinfo=UTC), Decimal("3.0")),  # no match on right
    ]
    right = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("10.0")),
        (datetime(2026, 1, 2, tzinfo=UTC), Decimal("20.0")),
        (datetime(2026, 1, 4, tzinfo=UTC), Decimal("40.0")),  # no match on left
    ]
    out = _join_by_date(left, right)
    assert out == [
        (date(2026, 1, 1), Decimal("1.0"), Decimal("10.0")),
        (date(2026, 1, 2), Decimal("2.0"), Decimal("20.0")),
    ]


def test_join_by_month_forward_fills():
    """Monthly FEDFUNDS applies to every day of that month."""
    daily = [
        (datetime(2026, 1, 5, tzinfo=UTC), Decimal("2.5")),
        (datetime(2026, 1, 20, tzinfo=UTC), Decimal("2.6")),
        (datetime(2026, 2, 5, tzinfo=UTC), Decimal("2.7")),
        (datetime(2026, 3, 5, tzinfo=UTC), Decimal("2.8")),  # March has no FEDFUNDS row
    ]
    monthly = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("4.5")),
        (datetime(2026, 2, 1, tzinfo=UTC), Decimal("4.75")),
    ]
    out = _join_by_month(daily, monthly)
    # Jan 5, Jan 20, Feb 5 — March filtered out
    assert len(out) == 3
    assert out[0] == (date(2026, 1, 5), Decimal("2.5"), Decimal("4.5"))
    assert out[1] == (date(2026, 1, 20), Decimal("2.6"), Decimal("4.5"))
    assert out[2] == (date(2026, 2, 5), Decimal("2.7"), Decimal("4.75"))


def _fake_loader(rows_by_code):
    """Build a fake _load_series that returns canned rows per code."""
    def _loader(session, code):
        return rows_by_code.get(code, [])
    return _loader


def test_fetch_yield_curve_spread(monkeypatch):
    dgs10 = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("4.6")),
        (datetime(2026, 1, 2, tzinfo=UTC), Decimal("4.7")),
    ]
    dgs2 = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("4.3")),
        (datetime(2026, 1, 2, tzinfo=UTC), Decimal("4.4")),
    ]
    monkeypatch.setattr(
        derived_module,
        "_load_series",
        _fake_loader({"DGS10": dgs10, "DGS2": dgs2}),
    )
    monkeypatch.setattr(derived_module, "get_db_session", lambda: _FakeSession())
    obs = DerivedConnector().fetch_series("US_2Y10Y_SPREAD")
    assert len(obs) == 2
    assert obs[0].value == Decimal("0.3")
    assert obs[1].value == Decimal("0.3")
    assert obs[0].source_series_id == "US_2Y10Y_SPREAD"


def test_fetch_real_rate(monkeypatch):
    dgs10 = [(datetime(2026, 1, 1, tzinfo=UTC), Decimal("4.6"))]
    breakeven = [(datetime(2026, 1, 1, tzinfo=UTC), Decimal("2.3"))]
    monkeypatch.setattr(
        derived_module,
        "_load_series",
        _fake_loader({"DGS10": dgs10, "T10YIE": breakeven}),
    )
    monkeypatch.setattr(derived_module, "get_db_session", lambda: _FakeSession())
    obs = DerivedConnector().fetch_series("US_10Y_REAL")
    assert len(obs) == 1
    assert obs[0].value == Decimal("2.3")


def test_fetch_fed_ecb_diff_monthly(monkeypatch):
    """Monthly FEDFUNDS joined to daily ECB_MRO via forward-fill."""
    fedfunds = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("5.25")),
        (datetime(2026, 2, 1, tzinfo=UTC), Decimal("5.50")),
    ]
    ecb_mro = [
        (datetime(2026, 1, 15, tzinfo=UTC), Decimal("4.0")),
        (datetime(2026, 2, 15, tzinfo=UTC), Decimal("4.25")),
    ]
    monkeypatch.setattr(
        derived_module,
        "_load_series",
        _fake_loader({"FEDFUNDS": fedfunds, "ECB_MRO": ecb_mro}),
    )
    monkeypatch.setattr(derived_module, "get_db_session", lambda: _FakeSession())
    obs = DerivedConnector().fetch_series("FED_ECB_DIFF")
    assert len(obs) == 2
    assert obs[0].value == Decimal("1.25")  # 5.25 - 4.0
    assert obs[1].value == Decimal("1.25")  # 5.50 - 4.25


def test_date_range_filter(monkeypatch):
    dgs10 = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("4.5")),
        (datetime(2026, 1, 2, tzinfo=UTC), Decimal("4.6")),
        (datetime(2026, 1, 3, tzinfo=UTC), Decimal("4.7")),
    ]
    dgs2 = [
        (datetime(2026, 1, 1, tzinfo=UTC), Decimal("4.0")),
        (datetime(2026, 1, 2, tzinfo=UTC), Decimal("4.0")),
        (datetime(2026, 1, 3, tzinfo=UTC), Decimal("4.0")),
    ]
    monkeypatch.setattr(
        derived_module,
        "_load_series",
        _fake_loader({"DGS10": dgs10, "DGS2": dgs2}),
    )
    monkeypatch.setattr(derived_module, "get_db_session", lambda: _FakeSession())
    obs = DerivedConnector().fetch_series(
        "US_2Y10Y_SPREAD",
        start=date(2026, 1, 2),
        end=date(2026, 1, 2),
    )
    assert len(obs) == 1
    assert obs[0].value == Decimal("0.6")


def test_missing_input_returns_empty(monkeypatch):
    """If one input has no data, return [] gracefully."""
    monkeypatch.setattr(
        derived_module,
        "_load_series",
        _fake_loader({"DGS10": [], "DGS2": []}),
    )
    monkeypatch.setattr(derived_module, "get_db_session", lambda: _FakeSession())
    assert DerivedConnector().fetch_series("US_2Y10Y_SPREAD") == []


class _FakeSession:
    """Minimal session stand-in; close() is the only method we touch."""
    def close(self):
        pass
