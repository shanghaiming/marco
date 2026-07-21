"""Celery tasks for scheduled email reports."""
import logging

from app.config import get_settings
from app.core.reports import dispatch_report
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.reports.send_daily_report", bind=True, max_retries=2)
def send_daily_report(self) -> dict:
    """Send the daily macro digest to configured recipients."""
    settings = get_settings()
    if not settings.reports_enabled:
        logger.info("Reports not enabled (smtp_host or report_recipients missing); skipping daily")
        return {"status": "skipped", "reason": "reports_disabled"}
    try:
        return dispatch_report(kind="daily", settings=settings)
    except Exception as exc:
        logger.exception("Daily report failed")
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries)) from exc


@celery_app.task(name="app.tasks.reports.send_weekly_report", bind=True, max_retries=2)
def send_weekly_report(self) -> dict:
    """Send the weekly macro digest to configured recipients."""
    settings = get_settings()
    if not settings.reports_enabled:
        logger.info("Reports not enabled; skipping weekly")
        return {"status": "skipped", "reason": "reports_disabled"}
    try:
        return dispatch_report(kind="weekly", settings=settings)
    except Exception as exc:
        logger.exception("Weekly report failed")
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries)) from exc
