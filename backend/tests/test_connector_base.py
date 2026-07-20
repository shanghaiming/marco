"""Tests for connector base and Observation dataclass."""
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.connectors.base import BaseConnector, IndicatorDef, Observation


def test_observation_creation():
    o = Observation(
        source_series_id="CPIAUCSL",
        timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        value=Decimal("308.417"),
    )
    assert o.source_series_id == "CPIAUCSL"
    assert o.value == Decimal("308.417")


def test_observation_value_can_be_none():
    o = Observation(
        source_series_id="X",
        timestamp=datetime(2024, 1, 1, tzinfo=UTC),
        value=None,
    )
    assert o.value is None


def test_indicator_def_creation():
    d = IndicatorDef(
        source_series_id="CPIAUCSL",
        code="CPIAUCSL",
        name="US CPI",
        frequency="M",
        unit="index",
        category="inflation",
        country="US",
    )
    assert d.frequency == "M"
    assert d.country == "US"


def test_base_connector_cannot_instantiate():
    """BaseConnector is abstract."""
    with pytest.raises(TypeError):
        BaseConnector()  # type: ignore[abstract]


def test_base_connector_concrete_works():
    class Dummy(BaseConnector):
        source_code = "dummy"

        def fetch_series(self, series_id, start=None, end=None):
            return [
                Observation(
                    source_series_id=series_id,
                    timestamp=datetime(2024, 1, 1, tzinfo=UTC),
                    value=Decimal("1.0"),
                )
            ]

        def list_indicators(self):
            return [IndicatorDef(source_series_id="X", code="X", name="X", frequency="D")]

    d = Dummy()
    obs = d.fetch_series("X")
    assert len(obs) == 1
    inds = d.list_indicators()
    assert len(inds) == 1
