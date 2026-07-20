"""Indicator endpoints."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import Indicator, SeriesMetadata, TimeSeries
from app.schemas.indicator import (
    IndicatorDetail,
    IndicatorSeries,
    IndicatorSummary,
    ObservationPoint,
)

router = APIRouter(prefix="/api/indicators", tags=["indicators"])


@router.get("", response_model=list[IndicatorSummary])
def list_indicators(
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
    stmt = stmt.order_by(Indicator.category, Indicator.country, Indicator.code).limit(limit).offset(offset)
    rows = db.scalars(stmt).all()
    return [IndicatorSummary.model_validate(r, from_attributes=True) for r in rows]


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

    stmt = select(TimeSeries).where(TimeSeries.series_id == sm.id)
    if start:
        stmt = stmt.where(TimeSeries.timestamp >= start)
    if end:
        stmt = stmt.where(TimeSeries.timestamp <= end)
    stmt = stmt.order_by(TimeSeries.timestamp.asc()).limit(limit)
    rows = db.scalars(stmt).all()
    return IndicatorSeries(
        indicator=IndicatorSummary.model_validate(ind, from_attributes=True),
        observations=[ObservationPoint(timestamp=r.timestamp, value=r.value) for r in rows],
    )
