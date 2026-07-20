"""Tests for ingestion task logic (without Celery broker)."""
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.connectors.base import BaseConnector, IndicatorDef, Observation
from app.models import (
    Base,
    DataSource,
    Indicator,
    IngestionLog,
    SeriesMetadata,
    TimeSeries,
)
from app.tasks.ingestion import register_indicators, sync_series, sync_source


@pytest.fixture
def memory_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


class _CtxSessionFactory:
    """When called (like get_db_session()), returns the underlying Session directly."""

    def __init__(self, session: Session):
        self._session = session

    def __call__(self):
        return self._session


def test_register_indicators_inserts_new(memory_db):
    src = DataSource(code="fred", name="FRED", connector="app.connectors.fred.FREDConnector")
    with Session(memory_db) as s:
        s.add(src)
        s.commit()

        defs = [IndicatorDef("X", "X", "X", "M", "index", "test", "US")]
        register_indicators(s, src, defs)
        s.commit()

        assert s.query(Indicator).count() == 1
        ind = s.query(Indicator).first()
        assert ind.code == "X"


def test_register_indicators_idempotent(memory_db):
    src = DataSource(code="fred", name="FRED", connector="x")
    with Session(memory_db) as s:
        s.add(src)
        s.commit()
        defs = [IndicatorDef("X", "X", "X", "M")]
        register_indicators(s, src, defs)
        s.commit()
        register_indicators(s, src, [IndicatorDef("X", "X", "X-updated", "M")])
        s.commit()
        assert s.query(Indicator).count() == 1
        assert s.query(Indicator).first().name == "X-updated"


def test_sync_series_upserts_observations(memory_db):
    with Session(memory_db) as s:
        src = DataSource(code="yahoo", name="Yahoo", connector="y")
        s.add(src)
        s.commit()
        ind = Indicator(code="X", name="X", source_id=src.id, frequency="D")
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(indicator_id=ind.id, source_series_id="X", frequency="D")
        s.add(sm)
        s.commit()

        obs_list = [
            Observation("X", datetime(2024, 1, 1, tzinfo=UTC), Decimal("1.0")),
            Observation("X", datetime(2024, 1, 2, tzinfo=UTC), Decimal("2.0")),
        ]
        n = sync_series(s, sm, obs_list)
        s.commit()
        assert n == 2
        assert s.query(TimeSeries).count() == 2

        n2 = sync_series(s, sm, obs_list)
        s.commit()
        assert n2 == 0
        assert s.query(TimeSeries).count() == 2


def test_sync_source_logs_success(memory_db, monkeypatch):
    with Session(memory_db) as s:
        src = DataSource(code="akshare", name="AKShare", connector="x")
        s.add(src)
        s.commit()

        class FakeConnector(BaseConnector):
            source_code = "akshare"

            def list_indicators(self):
                return [IndicatorDef("Y", "Y", "Y", "M")]

            def fetch_series(self, series_id, start=None, end=None):
                return [
                    Observation(series_id, datetime(2024, 1, 1, tzinfo=UTC), Decimal("1.0")),
                ]

        monkeypatch.setattr("app.tasks.ingestion.get_connector_class", lambda path: FakeConnector)
        monkeypatch.setattr("app.tasks.ingestion.get_db_session", lambda: s)
        result = sync_source("akshare")
        assert result["status"] == "success"

        log = s.query(IngestionLog).filter_by(status="success").first()
        assert log is not None
        assert log.records_fetched >= 1


def test_sync_source_logs_failure(memory_db, monkeypatch):
    with Session(memory_db) as s:
        src = DataSource(code="fred", name="FRED", connector="x")
        s.add(src)
        s.commit()

        class BrokenConnector:
            source_code = "fred"

            def __init__(self, *args, **kwargs):
                pass

            def list_indicators(self):
                raise RuntimeError("network down")

            def fetch_series(self, series_id, start=None, end=None):
                return []

        monkeypatch.setattr("app.tasks.ingestion.get_connector_class", lambda path: BrokenConnector)
        monkeypatch.setattr("app.tasks.ingestion.get_db_session", lambda: s)
        sync_source("fred")

        log = s.query(IngestionLog).filter_by(status="failed").first()
        assert log is not None
        assert "network down" in (log.error_message or "")
