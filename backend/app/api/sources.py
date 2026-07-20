"""Source + log endpoints."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db import get_db
from app.models import DataSource, IngestionLog
from app.schemas.source import DataSourceOut, IngestionLogOut, SyncTriggerResponse
from app.tasks.ingestion import sync_source

router = APIRouter(prefix="/api/sources", tags=["sources"])


class BackfillRequest(BaseModel):
    start: date
    end: date | None = None


@router.get("", response_model=list[DataSourceOut])
def list_sources(
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DataSourceOut]:
    rows = db.scalars(select(DataSource).order_by(DataSource.code)).all()
    return [DataSourceOut.model_validate(r, from_attributes=True) for r in rows]


@router.get("/{source_code}/logs", response_model=list[IngestionLogOut])
def list_source_logs(
    source_code: str,
    limit: int = Query(100, ge=1, le=500),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[IngestionLogOut]:
    src = db.scalar(select(DataSource).where(DataSource.code == source_code))
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    stmt = (
        select(IngestionLog)
        .where(IngestionLog.source_id == src.id)
        .order_by(IngestionLog.started_at.desc())
        .limit(limit)
    )
    rows = db.scalars(stmt).all()
    return [IngestionLogOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/{source_code}/sync", response_model=SyncTriggerResponse)
def trigger_sync(
    source_code: str,
    _: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SyncTriggerResponse:
    src = db.scalar(select(DataSource).where(DataSource.code == source_code))
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    result = sync_source(source_code)
    return SyncTriggerResponse(**result)


@router.post("/{source_code}/backfill", response_model=SyncTriggerResponse)
def trigger_backfill(
    source_code: str,
    body: BackfillRequest,
    _: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SyncTriggerResponse:
    """Backfill historical data between [start, end] (end defaults to today)."""
    src = db.scalar(select(DataSource).where(DataSource.code == source_code))
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    result = sync_source(source_code, start=body.start, end=body.end)
    return SyncTriggerResponse(**result)
