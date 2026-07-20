"""Source + log endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db import get_db
from app.models import DataSource, IngestionLog
from app.schemas.source import (
    BackfillRequest,
    DataSourceOut,
    IngestionLogOut,
    SyncTriggerResponse,
)
from app.tasks.ingestion import sync_source, sync_source_task

router = APIRouter(prefix="/api/sources", tags=["sources"])

_CACHE_PRIVATE_60 = "private, max-age=60"


@router.get("", response_model=list[DataSourceOut])
def list_sources(
    response: Response,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DataSourceOut]:
    rows = db.scalars(select(DataSource).order_by(DataSource.code)).all()
    response.headers["Cache-Control"] = _CACHE_PRIVATE_60
    response.headers["Vary"] = "Authorization"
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
    """Run a default-window sync synchronously. For historical backfill use /backfill."""
    src = db.scalar(select(DataSource).where(DataSource.code == source_code))
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    result = sync_source(source_code)
    return SyncTriggerResponse(**result)


@router.post("/{source_code}/backfill", response_model=SyncTriggerResponse, status_code=202)
def trigger_backfill(
    source_code: str,
    body: BackfillRequest,
    _: str = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SyncTriggerResponse:
    """Dispatch a backfill job to Celery. Returns immediately with task_id.

    Backfill windows can be large (up to 10 years) and the underlying sync
    hits external APIs and writes thousands of rows — running it inline in
    the HTTP request thread would block uvicorn workers and risk timeouts.
    Client polls /logs or Celery result to observe progress.
    """
    src = db.scalar(select(DataSource).where(DataSource.code == source_code))
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    async_result = sync_source_task.delay(
        source_code,
        start=body.start.isoformat(),
        end=body.end.isoformat() if body.end else None,
    )
    return SyncTriggerResponse(
        source=source_code,
        status="queued",
        task_id=async_result.id,
    )
