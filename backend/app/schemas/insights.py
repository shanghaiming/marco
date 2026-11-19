"""Schemas for the think-tank insights API."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class Mover(BaseModel):
    """A series that moved meaningfully, standardized for cross-asset compare."""
    code: str
    label: str
    latest: float
    chg_1d: float | None = None
    chg_5d: float | None = None
    chg_20d: float | None = None
    pct_5d: float | None = None
    sigma_5d: float | None = None
    spark: list[float] = []


class ThermometerRow(BaseModel):
    """Where a key series sits in its own history (0 = floor, 100 = ceiling)."""
    code: str
    label: str
    group: str
    latest: float
    unit: str
    percentile: float | None = None
    lo: float | None = None
    hi: float | None = None
    stale_days: int | None = None


class Signal(BaseModel):
    """A rule-engine finding, in analyst language."""
    id: str
    severity: str  # "critical" | "warn" | "info"
    title: str
    detail: str
    refs: list[str] = []


class InsightsPayload(BaseModel):
    as_of: datetime
    narrative: list[str]
    movers_up: list[Mover]
    movers_down: list[Mover]
    thermometer: list[ThermometerRow]
    signals: list[Signal]
    data_notes: list[str] = []
