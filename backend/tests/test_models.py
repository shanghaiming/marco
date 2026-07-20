"""Tests for SQLAlchemy models."""
from datetime import UTC, date, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import (
    Base,
    DataSource,
    Indicator,
    IngestionLog,
    SeriesMetadata,
    TimeSeries,
)


def test_models_create_schema():
    """All models should be creatable in a fresh sqlite DB."""
    engine = create_engine("sqlite:///:memory:", echo=False)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        src = DataSource(code="fred", name="FRED", connector="app.connectors.fred.FREDConnector")
        session.add(src)
        session.flush()

        ind = Indicator(
            code="CPIAUCSL",
            name="US CPI All Urban Consumers",
            source_id=src.id,
            frequency="M",
            unit="index",
            category="inflation",
            country="US",
        )
        session.add(ind)
        session.flush()

        sm = SeriesMetadata(
            indicator_id=ind.id,
            source_series_id="CPIAUCSL",
            frequency="M",
            units="index",
            observation_start=date(2010, 1, 1),
            observation_end=date(2024, 1, 1),
        )
        session.add(sm)
        session.flush()

        ts = TimeSeries(
            series_id=sm.id,
            timestamp=datetime(2024, 1, 1, tzinfo=UTC),
            value=308.417,
        )
        session.add(ts)

        log = IngestionLog(
            source_id=src.id,
            series_id=sm.id,
            started_at=datetime(2024, 1, 2, tzinfo=UTC),
            finished_at=datetime(2024, 1, 2, tzinfo=UTC),
            status="success",
            records_fetched=1,
        )
        session.add(log)
        session.commit()

        assert session.query(DataSource).count() == 1
        assert session.query(Indicator).count() == 1
        assert session.query(SeriesMetadata).count() == 1
        assert session.query(TimeSeries).count() == 1
        assert session.query(IngestionLog).count() == 1
