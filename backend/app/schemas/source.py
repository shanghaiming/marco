"""DataSource and IngestionLog schemas."""
from datetime import datetime

from pydantic import BaseModel


class DataSourceOut(BaseModel):
    id: int
    code: str
    name: str
    connector: str
    base_url: str | None = None
    enabled: bool
    created_at: datetime | None = None
    updated_at: datetime | None = None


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
