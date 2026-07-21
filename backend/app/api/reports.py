"""Email report API: configuration status, preview, and on-demand send."""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import get_settings
from app.core.reports import build_report, dispatch_report, render_html
from app.db import get_db

router = APIRouter(prefix="/api/reports", tags=["reports"])


class ReportStatus(BaseModel):
    enabled: bool
    smtp_host: str
    smtp_port: int
    smtp_from: str
    recipients: list[str]
    base_url: str


class ReportPreview(BaseModel):
    window_label: str
    generated_at: datetime
    alerts_fired: int
    alerts_unacked: int
    movers_count: int
    html: str


class ReportSendResult(BaseModel):
    ok: bool
    kind: str
    recipients: list[str]
    alerts_fired: int
    alerts_unacked: int
    movers: int


@router.get("/status", response_model=ReportStatus)
def get_status(
    response: Response,
    _: str = Depends(get_current_user),
) -> ReportStatus:
    settings = get_settings()
    response.headers["Cache-Control"] = "private, max-age=30"
    response.headers["Vary"] = "Authorization"
    return ReportStatus(
        enabled=settings.reports_enabled,
        smtp_host=settings.smtp_host or "",
        smtp_port=settings.smtp_port,
        smtp_from=settings.smtp_from or "",
        recipients=settings.report_recipients_list,
        base_url=settings.report_base_url or "",
    )


@router.get("/preview", response_model=ReportPreview)
def preview(
    response: Response,
    kind: str = "daily",
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportPreview:
    """Render a report for the current window without sending it. Returns HTML."""
    if kind not in {"daily", "weekly"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="kind must be 'daily' or 'weekly'",
        )
    settings = get_settings()
    until = datetime.now(UTC)
    if kind == "weekly":
        since = until - timedelta(days=7)
        label = "Past 7 days"
        lookback = 7
    else:
        since = until - timedelta(days=1)
        label = "Past 24 hours"
        lookback = 1
    data = build_report(
        db,
        since=since,
        until=until,
        window_label=label,
        mover_lookback_days=lookback,
    )
    html = render_html(data, settings)
    response.headers["Cache-Control"] = "no-store"
    return ReportPreview(
        window_label=label,
        generated_at=data.generated_at,
        alerts_fired=data.alerts_fired,
        alerts_unacked=data.alerts_unacked,
        movers_count=len(data.movers),
        html=html,
    )


@router.post("/send", response_model=ReportSendResult)
def send_now(
    kind: str = "daily",
    _: str = Depends(get_current_user),
) -> ReportSendResult:
    """Send a report immediately to the configured recipients (admin only)."""
    if kind not in {"daily", "weekly"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="kind must be 'daily' or 'weekly'",
        )
    settings = get_settings()
    if not settings.reports_enabled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Reports disabled — set SMTP_HOST, SMTP_FROM, and "
                "REPORT_RECIPIENTS in the environment."
            ),
        )
    try:
        result = dispatch_report(kind=kind, settings=settings)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    return ReportSendResult(
        ok=True,
        kind=result["kind"],
        recipients=result["recipients"],
        alerts_fired=result["alerts_fired"],
        alerts_unacked=result["alerts_unacked"],
        movers=result["movers"],
    )
