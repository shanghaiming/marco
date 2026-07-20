"""Tests for NbscConnector (direct stats.gov.cn via nbsc library)."""
import sys
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock

import pandas as pd
import pytest

from app.connectors.base import BaseConnector
from app.connectors import nbsc_connector


@pytest.fixture(autouse=True)
def _patch_nbsc(monkeypatch):
    """Replace the `nbsc` library import inside the connector with a mock.

    This avoids hitting NBS network during tests.
    """
    fake = MagicMock()
    monkeypatch.setattr(nbsc_connector, "_nbsc", fake)
    yield fake


def _make_monthly_series(values):
    """Build a pandas Series with monthly PeriodIndex matching nbsc format."""
    idx = pd.period_range(start="2024-01", periods=len(values), freq="M")
    return pd.Series(values, index=idx, dtype="float64")


def _make_quarterly_series(values):
    idx = pd.period_range(start="2024Q1", periods=len(values), freq="Q")
    return pd.Series(values, index=idx, dtype="float64")


def test_source_code():
    assert nbsc_connector.NbscConnector.source_code == "statsgov"


def test_enabled_when_lib_present():
    c = nbsc_connector.NbscConnector()
    assert c.enabled is True


def test_disabled_when_lib_missing(monkeypatch):
    monkeypatch.setattr(nbsc_connector, "_nbsc", None)
    c = nbsc_connector.NbscConnector()
    assert c.enabled is False
    assert c.fetch_series("CN_M0_YOY") == []


def test_list_indicators_includes_new_codes():
    c = nbsc_connector.NbscConnector()
    codes = {i.code for i in c.list_indicators()}
    # Critical new indicators from NBS direct
    assert {
        "CN_M0_ABS",
        "CN_M0_YOY",
        "CN_M1_ABS",
        "CN_M1_YOY",
        "CN_M2_ABS",
        "CN_PMI_COMPOSITE",
        "CN_PPI_MOM",
        "CN_UNEMPLOYMENT_URBAN",
        "CN_GDP_REAL_QUARTERLY",
        "CN_GDP_QOQ_GROWTH",
        "CN_CPI_MOM",
    } <= codes


def test_fetch_unknown_returns_empty(_patch_nbsc):
    c = nbsc_connector.NbscConnector()
    assert c.fetch_series("UNKNOWN_CODE") == []


def test_fetch_m0_yoy_monthly(_patch_nbsc):
    _patch_nbsc.get_m0_yoy.return_value = _make_monthly_series([8.1, 8.7, 9.2])
    c = nbsc_connector.NbscConnector()
    obs = c.fetch_series("CN_M0_YOY")
    assert len(obs) == 3
    assert obs[0].value == Decimal("8.1")
    assert obs[0].timestamp == datetime(2024, 1, 1, tzinfo=UTC)
    assert obs[2].value == Decimal("9.2")
    assert obs[2].timestamp == datetime(2024, 3, 1, tzinfo=UTC)
    assert all(o.source_series_id == "CN_M0_YOY" for o in obs)


def test_fetch_gdp_real_quarterly(_patch_nbsc):
    _patch_nbsc.get_gdp_real.return_value = _make_quarterly_series(
        [320000.0, 290000.0, 310000.0, 374444.5]
    )
    c = nbsc_connector.NbscConnector()
    obs = c.fetch_series("CN_GDP_REAL_QUARTERLY")
    assert len(obs) == 4
    assert obs[0].timestamp == datetime(2024, 1, 1, tzinfo=UTC)
    assert obs[3].timestamp == datetime(2024, 10, 1, tzinfo=UTC)
    assert obs[3].value == Decimal("374444.5")


def test_fetch_filters_nan_values(_patch_nbsc):
    series = pd.Series(
        [1.5, float("nan"), 2.5, None],
        index=pd.period_range("2024-01", periods=4, freq="M"),
        dtype="object",
    )
    _patch_nbsc.get_m1_yoy.return_value = series
    c = nbsc_connector.NbscConnector()
    obs = c.fetch_series("CN_M1_YOY")
    assert len(obs) == 2
    assert obs[0].value == Decimal("1.5")
    assert obs[1].value == Decimal("2.5")


def test_fetch_date_range_filter(_patch_nbsc):
    _patch_nbsc.get_m2.return_value = _make_monthly_series(
        [100, 110, 120, 130, 140]
    )
    from datetime import date

    c = nbsc_connector.NbscConnector()
    obs = c.fetch_series(
        "CN_M2_ABS",
        start=date(2024, 2, 15),
        end=date(2024, 4, 1),
    )
    # Months indexed: 2024-01..2024-05
    # Filter [2024-02-15, 2024-04-01] keeps 2024-03-01 (Mar) and 2024-04-01 (Apr)
    assert [o.timestamp.month for o in obs] == [3, 4]


def test_fetch_handles_not_implemented(_patch_nbsc):
    """Some nbsc functions raise NotImplementedError for series awaiting port."""
    _patch_nbsc.get_real_estate_investment_accumulated.side_effect = NotImplementedError(
        "not ported"
    )
    c = nbsc_connector.NbscConnector()
    # This indicator is NOT in our catalog, so just returns empty
    assert c.fetch_series("CN_M0_YOY") == []  # default mock returns MagicMock not Series
    # but the real path: code in catalog, fetch fails → empty
    _patch_nbsc.get_m0_yoy.side_effect = NotImplementedError("not ported")
    assert c.fetch_series("CN_M0_YOY") == []


def test_fetch_handles_exception(_patch_nbsc):
    _patch_nbsc.get_composite_pmi.side_effect = RuntimeError("network error")
    c = nbsc_connector.NbscConnector()
    assert c.fetch_series("CN_PMI_COMPOSITE") == []


def test_fetch_handles_empty_series(_patch_nbsc):
    _patch_nbsc.get_ppi_mom.return_value = pd.Series([], dtype="float64")
    c = nbsc_connector.NbscConnector()
    assert c.fetch_series("CN_PPI_MOM") == []


def test_period_index_quarterly_start_of_quarter(_patch_nbsc):
    """Quarterly periods should map to the first day of the quarter."""
    _patch_nbsc.get_gdp_qoq_growth.return_value = pd.Series(
        [1.2, 1.5], index=pd.period_range("2025Q1", periods=2, freq="Q"), dtype="float64"
    )
    c = nbsc_connector.NbscConnector()
    obs = c.fetch_series("CN_GDP_QOQ_GROWTH")
    assert obs[0].timestamp == datetime(2025, 1, 1, tzinfo=UTC)
    assert obs[1].timestamp == datetime(2025, 4, 1, tzinfo=UTC)


def test_connector_is_base_connector_subclass():
    assert issubclass(nbsc_connector.NbscConnector, BaseConnector)
