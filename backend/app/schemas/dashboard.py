"""Dashboard & DashboardPanel schemas."""
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

VALID_CHART_TYPES = {"line", "area", "bar", "stat"}


class PanelBase(BaseModel):
    indicator_code: str = Field(..., min_length=1, max_length=64)
    title: str | None = Field(None, max_length=256)
    chart_type: str = Field("line", max_length=16)
    config: dict | None = None

    @model_validator(mode="after")
    def _validate_chart_type(self) -> "PanelBase":
        if self.chart_type not in VALID_CHART_TYPES:
            raise ValueError(
                f"chart_type must be one of {sorted(VALID_CHART_TYPES)}"
            )
        return self


class PanelCreate(PanelBase):
    position: int | None = None


class PanelUpdate(BaseModel):
    title: str | None = Field(None, max_length=256)
    chart_type: str | None = Field(None, max_length=16)
    position: int | None = None
    config: dict | None = None

    @model_validator(mode="after")
    def _validate_chart_type(self) -> "PanelUpdate":
        if self.chart_type is not None and self.chart_type not in VALID_CHART_TYPES:
            raise ValueError(
                f"chart_type must be one of {sorted(VALID_CHART_TYPES)}"
            )
        return self


class PanelOut(PanelBase):
    id: int
    dashboard_id: int
    position: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DashboardCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: str | None = None


class DashboardUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=128)
    description: str | None = None


class DashboardOut(BaseModel):
    id: int
    name: str
    description: str | None = None
    panels: list[PanelOut] = []
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DashboardSummary(BaseModel):
    """Lighter payload for list view — no panels."""

    id: int
    name: str
    description: str | None = None
    panel_count: int
    created_at: datetime | None = None
    updated_at: datetime | None = None
