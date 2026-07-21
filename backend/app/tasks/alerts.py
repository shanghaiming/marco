"""Celery tasks for the alert scanner."""
import logging
from datetime import UTC, datetime

from app.core.alert_scanner import scan_rules
from app.tasks.celery_app import celery_app
from app.tasks.ingestion import get_db_session

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.alerts.scan_alerts", bind=True, max_retries=2)
def scan_alerts(self) -> dict:
    """Scan all enabled alert rules against the latest observations.

    Writes one AlertEvent per rule that fires (deduplicated by
    observation_ts). Runs hourly via Beat; can also be triggered
    manually via POST /api/alerts/scan.
    """
    try:
        session = get_db_session()
        try:
            fired = scan_rules(session, now=datetime.now(UTC))
        finally:
            session.close()
        logger.info("Alert scan complete: %s events fired", fired)
        return {"events_fired": fired}
    except Exception as exc:
        logger.exception("Alert scan failed")
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries)) from exc
