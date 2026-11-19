"""Indicator endpoints."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.analysis.stats import change as stats_change
from app.db import get_db
from app.models import Indicator, SeriesMetadata, TimeSeries
from app.schemas.indicator import (
    FacetValue,
    IndicatorCard,
    IndicatorDetail,
    IndicatorFacets,
    IndicatorSeries,
    IndicatorSummary,
    ObservationPoint,
)

router = APIRouter(prefix="/api/indicators", tags=["indicators"])

# Read endpoints are stable per (data-update, query) pair. Allows the browser
# and any intermediate proxy to reuse responses for authenticated users.
_CACHE_PRIVATE_60 = "private, max-age=60"


@router.get("", response_model=list[IndicatorSummary])
def list_indicators(
    request: Request,
    response: Response,
    category: str | None = Query(None),
    country: str | None = Query(None),
    source_id: int | None = Query(None),
    q: str | None = Query(None, description="Full-text search on name/code"),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[IndicatorSummary]:
    stmt = select(Indicator)
    if category:
        stmt = stmt.where(Indicator.category == category)
    if country:
        stmt = stmt.where(Indicator.country == country)
    if source_id:
        stmt = stmt.where(Indicator.source_id == source_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Indicator.name.ilike(like)) | (Indicator.code.ilike(like)))
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.scalar(count_stmt) or 0)
    stmt = stmt.order_by(Indicator.category, Indicator.country, Indicator.code).limit(limit).offset(offset)
    rows = db.scalars(stmt).all()
    response.headers["X-Total-Count"] = str(total)
    response.headers["Cache-Control"] = _CACHE_PRIVATE_60
    # Vary by Authorization so cached responses are not shared across users
    existing_vary = response.headers.get("Vary", "")
    response.headers["Vary"] = ", ".join([v for v in [existing_vary, "Authorization"] if v])
    return [IndicatorSummary.model_validate(r, from_attributes=True) for r in rows]


@router.get("/cards", response_model=list[IndicatorCard])
def get_indicator_cards(
    request: Request,
    response: Response,
    category: str | None = Query(None),
    country: str | None = Query(None),
    source_id: int | None = Query(None),
    q: str | None = Query(None, description="Full-text search on name/code"),
    limit: int = Query(60, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[IndicatorCard]:
    """Card-grid view: indicator summary + last values + light deltas.

    One window-function query pulls the trailing ~90 observations for every
    indicator on the page, so the whole grid renders from a single request
    instead of N per-indicator series calls.
    """
    stmt = select(Indicator)
    if category:
        stmt = stmt.where(Indicator.category == category)
    if country:
        stmt = stmt.where(Indicator.country == country)
    if source_id:
        stmt = stmt.where(Indicator.source_id == source_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((Indicator.name.ilike(like)) | (Indicator.code.ilike(like)))
    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = int(db.scalar(count_stmt) or 0)
    rows = db.scalars(
        stmt.order_by(Indicator.category, Indicator.country, Indicator.code).limit(limit).offset(offset)
    ).all()

    # series_id per indicator (one series per indicator in this schema)
    ind_to_series: dict[int, int] = {}
    if rows:
        sm_rows = db.execute(
            select(SeriesMetadata.id, SeriesMetadata.indicator_id).where(
                SeriesMetadata.indicator_id.in_([i.id for i in rows])
            )
        ).all()
        ind_to_series = {ind_id: sm_id for sm_id, ind_id in sm_rows}

    values_by_series: dict[int, list[float]] = {}
    last_ts_by_series: dict[int, date] = {}
    if ind_to_series:
        rn = (
            func.row_number()
            .over(partition_by=TimeSeries.series_id, order_by=TimeSeries.timestamp.desc())
            .label("rn")
        )
        sub = (
            select(TimeSeries.series_id, TimeSeries.timestamp, TimeSeries.value, rn)
            .where(TimeSeries.series_id.in_(list(ind_to_series.values())))
            .subquery()
        )
        # Order by TIMESTAMP (not value) — a sparkline must read left→right in time.
        tail = db.execute(
            select(sub.c.series_id, sub.c.timestamp, sub.c.value)
            .where(sub.c.rn <= 90)
            .order_by(sub.c.series_id, sub.c.timestamp)
        ).all()
        for sm_id, ts, val in tail:
            if val is not None:
                values_by_series.setdefault(sm_id, []).append(float(val))
                d = ts.date() if isinstance(ts, datetime) else ts
                last_ts_by_series[sm_id] = max(last_ts_by_series.get(sm_id, d), d)

    cards: list[IndicatorCard] = []
    for ind in rows:
        sm_id = ind_to_series.get(ind.id, -1)
        vals = values_by_series.get(sm_id, [])
        cards.append(
            IndicatorCard(
                code=ind.code,
                name=ind.name,
                category=ind.category,
                country=ind.country,
                frequency=ind.frequency,
                unit=ind.unit,
                last_observed=ind.last_observed or last_ts_by_series.get(sm_id),
                latest_value=vals[-1] if vals else None,
                chg_1d=stats_change(vals, 1),
                chg_20d=stats_change(vals, 20),
                spark=vals[-90:],
            )
        )

    response.headers["X-Total-Count"] = str(total)
    response.headers["Cache-Control"] = _CACHE_PRIVATE_60
    existing_vary = response.headers.get("Vary", "")
    response.headers["Vary"] = ", ".join([v for v in [existing_vary, "Authorization"] if v])
    return cards


@router.get("/facets", response_model=IndicatorFacets)
def get_indicator_facets(
    response: Response,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndicatorFacets:
    """Country/category counts for the browse page navigation.

    Two cheap GROUP BYs over the indicator table (no series joins) — the page
    shows the chip bar before any card payload arrives.
    """
    countries = [
        FacetValue(value=c, count=n)
        for c, n in db.execute(
            select(Indicator.country, func.count())
            .where(Indicator.country.is_not(None))
            .group_by(Indicator.country)
            .order_by(func.count().desc())
        ).all()
    ]
    categories = [
        FacetValue(value=c, count=n)
        for c, n in db.execute(
            select(Indicator.category, func.count())
            .where(Indicator.category.is_not(None))
            .group_by(Indicator.category)
            .order_by(func.count().desc())
        ).all()
    ]
    response.headers["Cache-Control"] = _CACHE_PRIVATE_60
    return IndicatorFacets(countries=countries, categories=categories)


@router.get("/{indicator_code}", response_model=IndicatorDetail)
def get_indicator(
    indicator_code: str,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndicatorDetail:
    ind = db.scalar(select(Indicator).where(Indicator.code == indicator_code))
    if ind is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Indicator not found")
    sm = db.scalar(select(SeriesMetadata).where(SeriesMetadata.indicator_id == ind.id))
    detail = IndicatorDetail.model_validate(ind, from_attributes=True)
    if sm is not None:
        detail.observation_start = sm.observation_start
        detail.observation_end = sm.observation_end
        detail.last_synced_at = sm.last_synced_at
    return detail


@router.get("/{indicator_code}/series", response_model=IndicatorSeries)
def get_indicator_series(
    indicator_code: str,
    request: Request,
    response: Response,
    start: date | None = Query(None),
    end: date | None = Query(None),
    limit: int = Query(5000, ge=1, le=50000),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IndicatorSeries:
    ind = db.scalar(select(Indicator).where(Indicator.code == indicator_code))
    if ind is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Indicator not found")
    sm = db.scalar(select(SeriesMetadata).where(SeriesMetadata.indicator_id == ind.id))
    if sm is None:
        return IndicatorSeries(
            indicator=IndicatorSummary.model_validate(ind, from_attributes=True),
            observations=[],
        )

    # ETag from series_id + data window + last sync. Cheap to compute and
    # lets clients short-circuit with a 304 when nothing changed.
    sync_token = int(sm.last_synced_at.timestamp()) if sm.last_synced_at else 0
    etag = f'"{ind.code}-{sm.id}-{sync_token}-{start or ""}-{end or ""}-{limit}"'
    if request.headers.get("if-none-match") == etag:
        response.status_code = status.HTTP_304_NOT_MODIFIED
        response.headers["ETag"] = etag
        response.headers["Cache-Control"] = _CACHE_PRIVATE_60
        return IndicatorSeries(
            indicator=IndicatorSummary.model_validate(ind, from_attributes=True),
            observations=[],
        )

    stmt = select(TimeSeries).where(TimeSeries.series_id == sm.id)
    if start:
        stmt = stmt.where(TimeSeries.timestamp >= start)
    if end:
        stmt = stmt.where(TimeSeries.timestamp <= end)
    # limit caps from the NEWEST side (charts want the tail, not 2016's first
    # N points) — fetch desc, then flip back to ascending for charting.
    stmt = stmt.order_by(TimeSeries.timestamp.desc()).limit(limit)
    rows = list(db.scalars(stmt).all())
    rows.reverse()

    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = _CACHE_PRIVATE_60
    response.headers["X-Series-Total"] = str(len(rows))
    response.headers["X-Last-Synced"] = (
        sm.last_synced_at.isoformat() if sm.last_synced_at else ""
    )
    return IndicatorSeries(
        indicator=IndicatorSummary.model_validate(ind, from_attributes=True),
        observations=[ObservationPoint(timestamp=r.timestamp, value=r.value) for r in rows],
    )
