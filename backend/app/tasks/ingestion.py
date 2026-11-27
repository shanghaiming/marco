"""Ingestion tasks. Each task syncs one or all sources."""
import importlib
import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.connectors.base import BaseConnector, IndicatorDef, Observation
from app.models import DataSource, Indicator, IngestionLog, SeriesMetadata, TimeSeries

logger = logging.getLogger(__name__)


def get_connector_class(connector_path: str) -> type[BaseConnector]:
    """Import a connector class by dotted path."""
    module_path, _, class_name = connector_path.rpartition(".")
    module = importlib.import_module(module_path)
    cls = getattr(module, class_name)
    if not isinstance(cls, type) or not issubclass(cls, BaseConnector):
        raise TypeError(f"{connector_path} is not a BaseConnector subclass")
    return cls


def get_db_session() -> Session:
    """DB session for use within tasks (not a FastAPI request)."""
    from app.db import get_session_factory

    return get_session_factory()()


def _instantiate(connector_cls: type[BaseConnector], source: DataSource) -> BaseConnector | None:
    """Instantiate connector with appropriate env-based config."""
    if source.code == "fred":
        from app.config import get_settings

        settings = get_settings()
        if not settings.fred_api_key:
            logger.warning("FRED_API_KEY missing; skipping FRED")
            return None
        return connector_cls(api_key=settings.fred_api_key)  # type: ignore[call-arg]
    return connector_cls()  # AKShare, Yahoo


def _normalize_country(country: str | None) -> str | None:
    """Fold ISO-3 connector codes (OECD SDMX uses USA/DEU/JPN...) into ISO-2
    so the UI groups indicators under one country key."""
    if country is None:
        return None
    return {
        "USA": "US", "DEU": "DE", "FRA": "FR", "GBR": "GB", "JPN": "JP",
        "CHN": "CN", "EUR": "EU", "EMU": "EU", "ZAF": "ZA", "IDN": "ID",
        "IND": "IN", "BRA": "BR", "RUS": "RU", "KOR": "KR",
    }.get(country, country)


def register_indicators(session: Session, source: DataSource, defs: list[IndicatorDef]) -> None:
    """Upsert indicators into DB."""
    for d in defs:
        existing = session.scalar(select(Indicator).where(Indicator.code == d.code))
        country = _normalize_country(d.country)
        if existing:
            existing.name = d.name
            existing.frequency = d.frequency
            existing.unit = d.unit
            existing.category = d.category
            existing.country = country
            existing.description = d.description
            existing.source_id = source.id
        else:
            session.add(
                Indicator(
                    code=d.code,
                    name=d.name,
                    source_id=source.id,
                    frequency=d.frequency,
                    unit=d.unit,
                    category=d.category,
                    country=country,
                    description=d.description,
                    tags=d.tags,
                )
            )
    session.flush()


def _normalize_ts(ts: datetime) -> datetime:
    """Normalize datetime to naive UTC for cross-DB consistency (sqlite drops tzinfo)."""
    if ts.tzinfo is not None:
        return ts.astimezone(UTC).replace(tzinfo=None)
    return ts


def sync_series(session: Session, series_meta: SeriesMetadata, obs_list: list[Observation]) -> int:
    """Upsert observations. Returns count of NEW rows inserted."""
    if not obs_list:
        return 0

    rows = [
        {
            "series_id": series_meta.id,
            "timestamp": _normalize_ts(o.timestamp),
            "value": o.value,
        }
        for o in obs_list
    ]

    if session.bind.dialect.name == "postgresql":
        stmt = pg_insert(TimeSeries).values(rows)
        stmt = stmt.on_conflict_do_nothing(index_elements=["series_id", "timestamp"])
        result = session.execute(stmt)
        inserted = result.rowcount or 0
    else:
        inserted = 0
        existing_keys = set(
            session.execute(
                select(TimeSeries.series_id, TimeSeries.timestamp).where(
                    TimeSeries.series_id == series_meta.id
                )
            ).all()
        )
        # Track seen keys across the batch too — a single fetch can carry the
        # same timestamp twice (e.g. akshare's RRR table), and executemany on
        # the full batch would violate the UNIQUE constraint.
        seen = set(existing_keys)
        for r in rows:
            key = (r["series_id"], r["timestamp"])
            if key in seen:
                continue
            seen.add(key)
            session.add(TimeSeries(**r))
            inserted += 1
        session.flush()

    series_meta.last_synced_at = datetime.now(UTC)
    if obs_list:
        starts = [o.timestamp.date() for o in obs_list]
        ends = [o.timestamp.date() for o in obs_list]
        series_meta.observation_start = (
            min([series_meta.observation_start or date.max, min(starts)])
            if series_meta.observation_start
            else min(starts)
        )
        series_meta.observation_end = (
            max([series_meta.observation_end or date.min, max(ends)])
            if series_meta.observation_end
            else max(ends)
        )
    return inserted


def _ensure_series_metadata(session: Session, indicator: Indicator) -> SeriesMetadata:
    sm = session.scalar(
        select(SeriesMetadata).where(SeriesMetadata.indicator_id == indicator.id)
    )
    if sm is None:
        sm = SeriesMetadata(
            indicator_id=indicator.id,
            source_series_id=indicator.code,
            frequency=indicator.frequency,
            units=indicator.unit,
        )
        session.add(sm)
        session.flush()
    return sm


def sync_source(source_code: str, start: date | None = None, end: date | None = None) -> dict:
    """Sync a single source. Returns summary dict.

    Pass `start` to backfill historical data (default: 10 years lookback).
    Pass `end` to fetch up to a specific date (default: today).
    """
    session = get_db_session()
    started_at = datetime.now(UTC)
    source: DataSource | None = None
    try:
        source = session.scalar(select(DataSource).where(DataSource.code == source_code))
        if source is None:
            raise RuntimeError(f"Source {source_code} not registered")
        if not source.enabled:
            logger.info("Source %s disabled, skipping", source_code)
            return {"source": source_code, "status": "skipped", "records": 0}

        connector_cls = get_connector_class(source.connector)
        connector = _instantiate(connector_cls, source)
        if connector is None:
            return {"source": source_code, "status": "skipped", "records": 0}
        getattr(connector, "reset_cache", lambda: None)()

        defs = connector.list_indicators()
        register_indicators(session, source, defs)
        session.commit()

        actual_end = end or date.today()
        actual_start = start or (actual_end - timedelta(days=10 * 365))

        total = 0
        failures = 0
        last_error: str | None = None

        for d in defs:
            ind = session.scalar(select(Indicator).where(Indicator.code == d.code))
            if ind is None:
                continue
            sm = _ensure_series_metadata(session, ind)
            session.commit()

            try:
                obs_list = connector.fetch_series(d.source_series_id, start=actual_start, end=actual_end)
                inserted = sync_series(session, sm, obs_list)
                total += inserted
                session.add(
                    IngestionLog(
                        source_id=source.id,
                        series_id=sm.id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        status="success",
                        records_fetched=len(obs_list),
                    )
                )
                session.commit()
            except Exception as exc:
                failures += 1
                last_error = str(exc)
                logger.exception("Failed to sync %s", d.code)
                session.add(
                    IngestionLog(
                        source_id=source.id,
                        series_id=sm.id,
                        started_at=started_at,
                        finished_at=datetime.now(UTC),
                        status="failed",
                        error_message=str(exc),
                    )
                )
                session.commit()

        # Update source health
        if failures == 0:
            source.last_success_at = datetime.now(UTC)
            source.last_records_fetched = total
            # Reset failure streak on success
            if source.failure_count > 0:
                source.failure_count = 0
                source.last_error_message = None
        else:
            source.last_failure_at = datetime.now(UTC)
            source.failure_count = (source.failure_count or 0) + 1
            source.last_error_message = last_error

        session.add(
            IngestionLog(
                source_id=source.id,
                series_id=None,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                status="success" if failures == 0 else "partial",
                records_fetched=total,
            )
        )
        session.commit()
        return {
            "source": source_code,
            "status": "success" if failures == 0 else "partial",
            "records": total,
            "failures": failures,
        }

    except Exception as exc:
        logger.exception("Source sync failed: %s", source_code)
        if source is not None:
            source.last_failure_at = datetime.now(UTC)
            source.failure_count = (source.failure_count or 0) + 1
            source.last_error_message = str(exc)
            session.add(
                IngestionLog(
                    source_id=source.id,
                    series_id=None,
                    started_at=started_at,
                    finished_at=datetime.now(UTC),
                    status="failed",
                    error_message=str(exc),
                )
            )
            session.commit()
        return {"source": source_code, "status": "failed", "error": str(exc)}
    finally:
        session.close()


def sync_all_sources() -> dict:
    """Sync every enabled source. Called by Celery Beat daily."""
    session = get_db_session()
    try:
        sources = session.scalars(select(DataSource).where(DataSource.enabled.is_(True))).all()
        results = {}
        for src in sources:
            results[src.code] = sync_source(src.code)
        return results
    finally:
        session.close()


from app.tasks.celery_app import celery_app  # noqa: E402


@celery_app.task(name="app.tasks.ingestion.sync_source", bind=True, max_retries=3)
def sync_source_task(self, source_code: str, start: str | None = None, end: str | None = None) -> dict:
    """Celery wrapper around sync_source. start/end as ISO date strings."""
    try:
        return sync_source(
            source_code,
            start=date.fromisoformat(start) if start else None,
            end=date.fromisoformat(end) if end else None,
        )
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries)) from exc


@celery_app.task(name="app.tasks.ingestion.sync_all_sources")
def sync_all_sources_task() -> dict:
    """Celery wrapper around sync_all_sources."""
    return sync_all_sources()


@celery_app.task(name="app.tasks.ingestion.sync_source_recent")
def sync_source_recent_task(source_code: str, days: int = 45) -> dict:
    """Incremental sync for the recurring beat schedule.

    Beat crontabs carry static args, so a rolling window must be computed at
    runtime: fetch only the trailing `days` (upsert dedupes overlap). Manual
    backfills keep the full-history default via sync_source_task.
    """
    return sync_source(source_code, start=date.today() - timedelta(days=days))



