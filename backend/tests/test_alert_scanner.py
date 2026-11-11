"""Tests for the alert scanner."""
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.alert_scanner import _format_message, evaluate, scan_rules
from app.main import seed_data_sources
from app.models import (
    AlertEvent,
    AlertRule,
    Base,
    DataSource,
    Indicator,
    SeriesMetadata,
    TimeSeries,
)


@pytest.fixture
def session_factory():
    """In-memory DB shared across one test; returns a session factory."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as s:
        seed_data_sources(s)
    yield factory
    Base.metadata.drop_all(engine)


def test_evaluate_threshold_operators():
    assert evaluate("gt", 5.0, 4.0, None) is True
    assert evaluate("gt", 5.0, 5.0, None) is False
    assert evaluate("gte", 5.0, 5.0, None) is True
    assert evaluate("lt", 3.0, 4.0, None) is True
    assert evaluate("lte", 4.0, 4.0, None) is True
    assert evaluate("gt", 4.0, 4.0, None) is False


def test_evaluate_crosses_above():
    # previous <= threshold < current
    assert evaluate("crosses_above", 5.0, 4.0, 3.0) is True
    assert evaluate("crosses_above", 5.0, 4.0, 4.0) is True  # prev == threshold OK
    # previous was already above — no cross
    assert evaluate("crosses_above", 5.0, 4.0, 4.5) is False
    # no previous — can't tell
    assert evaluate("crosses_above", 5.0, 4.0, None) is False


def test_evaluate_crosses_below():
    assert evaluate("crosses_below", 3.0, 4.0, 5.0) is True
    assert evaluate("crosses_below", 3.0, 4.0, 4.0) is True
    assert evaluate("crosses_below", 3.0, 4.0, 3.5) is False
    assert evaluate("crosses_below", 3.0, 4.0, None) is False


def test_evaluate_unknown_op_returns_false():
    assert evaluate("unknown_op", 1.0, 2.0, None) is False


def test_format_message_uses_symbol():
    msg = _format_message("DGS10", "gt", 5.0, 5.5)
    assert msg == "DGS10 > 5 (now 5.5)"


def _seed_indicator(session, code: str, values: list[float]) -> Indicator:
    src = session.query(DataSource).filter_by(code="fred").first()
    ind = Indicator(
        code=code,
        name=f"Test {code}",
        source_id=src.id,
        frequency="D",
    )
    session.add(ind)
    session.commit()
    sm = SeriesMetadata(indicator_id=ind.id, source_series_id=code, frequency="D")
    session.add(sm)
    session.commit()
    for i, v in enumerate(values):
        session.add(
            TimeSeries(
                series_id=sm.id,
                timestamp=datetime(2024, 1, i + 1, tzinfo=UTC),
                value=Decimal(str(v)),
            )
        )
    session.commit()
    return ind


def test_scan_fires_when_threshold_crossed(session_factory):
    with session_factory() as s:
        _seed_indicator(s, "RATE", [3.0, 4.0, 5.5])
        s.add(
            AlertRule(
                name="Rate too high",
                indicator_code="RATE",
                operator="gt",
                threshold=5.0,
                enabled=True,
            )
        )
        s.commit()

    with session_factory() as s:
        fired = scan_rules(s, now=datetime(2024, 2, 1, tzinfo=UTC))
    assert fired == 1

    with session_factory() as s:
        ev = s.query(AlertEvent).first()
        assert ev is not None
        assert ev.value == 5.5
        assert "RATE > 5" in ev.message
        rule = s.query(AlertRule).first()
        assert rule.last_fired_at is not None


def test_scan_does_not_refire_for_same_observation(session_factory):
    with session_factory() as s:
        _seed_indicator(s, "RATE", [3.0, 4.0, 5.5])
        s.add(
            AlertRule(
                name="Rate too high",
                indicator_code="RATE",
                operator="gt",
                threshold=5.0,
            )
        )
        s.commit()

    with session_factory() as s:
        first = scan_rules(s, now=datetime(2024, 2, 1, tzinfo=UTC))
    assert first == 1
    # Second scan on same data should not refire
    with session_factory() as s:
        second = scan_rules(s, now=datetime(2024, 2, 2, tzinfo=UTC))
    assert second == 0


def test_scan_skips_disabled_rules(session_factory):
    with session_factory() as s:
        _seed_indicator(s, "RATE", [3.0, 4.0, 5.5])
        s.add(
            AlertRule(
                name="Rate too high",
                indicator_code="RATE",
                operator="gt",
                threshold=5.0,
                enabled=False,
            )
        )
        s.commit()
    with session_factory() as s:
        fired = scan_rules(s)
    assert fired == 0


def test_scan_respects_crosses_above_semantics(session_factory):
    # prev=4.0, current=6.0, threshold=5.0 → fires
    with session_factory() as s:
        _seed_indicator(s, "RATE", [4.0, 6.0])
        s.add(
            AlertRule(
                name="Cross up",
                indicator_code="RATE",
                operator="crosses_above",
                threshold=5.0,
            )
        )
        s.commit()
    with session_factory() as s:
        fired = scan_rules(s)
    assert fired == 1

    # prev=6.0, current=5.5, threshold=5.0 → did NOT cross (still above)
    with session_factory() as s:
        s.query(AlertEvent).delete()
        s.query(AlertRule).delete()
        s.query(Indicator).filter_by(code="RATE2").delete()
        _seed_indicator(s, "RATE2", [6.0, 5.5])
        s.add(
            AlertRule(
                name="Cross up 2",
                indicator_code="RATE2",
                operator="crosses_above",
                threshold=5.0,
            )
        )
        s.commit()
    with session_factory() as s:
        fired = scan_rules(s)
    assert fired == 0


def test_scan_handles_missing_indicator(session_factory):
    with session_factory() as s:
        s.add(
            AlertRule(
                name="Phantom",
                indicator_code="DOES_NOT_EXIST",
                operator="gt",
                threshold=1.0,
            )
        )
        s.commit()
    with session_factory() as s:
        fired = scan_rules(s)
    assert fired == 0


def test_scan_skips_when_value_is_none(session_factory):
    """Missing latest value should not crash or fire."""
    with session_factory() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="WITH_NULL",
            name="Null last",
            source_id=src.id,
            frequency="D",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id="WITH_NULL", frequency="D")
        s.add(sm)
        s.commit()
        s.add(
            TimeSeries(
                series_id=sm.id,
                timestamp=datetime(2024, 1, 1, tzinfo=UTC),
                value=None,
            )
        )
        s.commit()
        s.add(
            AlertRule(
                name="Null rule",
                indicator_code="WITH_NULL",
                operator="gt",
                threshold=0.5,
            )
        )
        s.commit()
    with session_factory() as s:
        fired = scan_rules(s)
    assert fired == 0
