"""Indicator schemas."""
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class IndicatorSummary(BaseModel):
    id: int
    code: str
    name: str
    source_id: int
    frequency: str
    unit: str | None = None
    category: str | None = None
    country: str | None = None
    description: str | None = None
    first_observed: date | None = None
    last_observed: date | None = None


class IndicatorDetail(IndicatorSummary):
    tags: dict | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    observation_start: date | None = None
    observation_end: date | None = None
    last_synced_at: datetime | None = None


class ObservationPoint(BaseModel):
    timestamp: datetime
    value: Decimal | None


class IndicatorSeries(BaseModel):
    indicator: IndicatorSummary
    observations: list[ObservationPoint] = Field(default_factory=list)


class IndicatorCard(BaseModel):
    """Indicator + inline-chart payload for the card-grid browse view."""

    code: str
    name: str
    category: str | None = None
    country: str | None = None
    frequency: str
    unit: str | None = None
    last_observed: date | None = None
    latest_value: float | None = None
    chg_1d: float | None = None
    chg_20d: float | None = None
    spark: list[float] = Field(default_factory=list)


class FacetValue(BaseModel):
    value: str
    count: int


class IndicatorFacets(BaseModel):
    """Dimension counts for the browse page's chip bar / group headers."""

    countries: list[FacetValue] = Field(default_factory=list)
    categories: list[FacetValue] = Field(default_factory=list)
