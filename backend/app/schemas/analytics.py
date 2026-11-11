"""Correlation & analytics schemas."""
from datetime import datetime

from pydantic import BaseModel


class CorrelationPoint(BaseModel):
    """One (x, y) pair aligned on timestamp — used for scatter + rolling charts."""

    timestamp: datetime
    x: float | None = None
    y: float | None = None


class CorrelationResponse(BaseModel):
    indicator_a: str
    indicator_b: str
    n: int
    pearson_r: float | None
    window_start: datetime | None = None
    window_end: datetime | None = None
    rolling_window: int | None = None
    rolling: list[CorrelationPoint] = []
    scatter: list[CorrelationPoint] = []
