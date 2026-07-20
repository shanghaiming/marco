"""DataSource and IngestionLog schemas."""
from datetime import date, datetime

from pydantic import BaseModel, model_validator


class DataSourceOut(BaseModel):
    id: int
    code: str
    name: str
    connector: str
    base_url: str | None = None
    enabled: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Health fields
    last_success_at: datetime | None = None
    last_failure_at: datetime | None = None
    failure_count: int = 0
    last_error_message: str | None = None
    last_records_fetched: int = 0


class IngestionLogOut(BaseModel):
    id: int
    source_id: int
    series_id: int | None = None
    started_at: datetime
    finished_at: datetime | None = None
    status: str
    records_fetched: int
    error_message: str | None = None


class SyncTriggerResponse(BaseModel):
    source: str
    status: str
    records: int | None = None
    error: str | None = None
    failures: int | None = None
    task_id: str | None = None


class BackfillRequest(BaseModel):
    """Backfill window. `end` defaults to today. Range capped at 10 years."""

    start: date
    end: date | None = None

    @model_validator(mode="after")
    def _validate_range(self) -> "BackfillRequest":
        effective_end = self.end or date.today()
        if self.start > effective_end:
            raise ValueError("start must be <= end")
        if (effective_end - self.start).days > 3653:  # ~10 years incl. leap days
            raise ValueError("backfill range too wide (max 10 years)")
        return self
