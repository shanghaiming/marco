"""Celery application and beat schedule."""
from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "marco",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_max_tasks_per_child=200,
    task_default_retry_delay=60,
    task_time_limit=60 * 30,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        # Stagger per-source daily syncs across morning hours UTC.
        # Yahoo is intentionally separate (4h cadence) because it rate-limits
        # by IP and would dominate a bulk run.
        "sync-fred-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=6, minute=0),
            "args": ("fred",),
        },
        "sync-ecb-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=6, minute=20),
            "args": ("ecb",),
        },
        "sync-boj-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=7, minute=0),
            "args": ("boj",),
        },
        "sync-pboc-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=7, minute=30),
            "args": ("pboc",),
        },
        "sync-akshare-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=30),
            "args": ("akshare",),
        },
        "sync-safe-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=0),
            "args": ("safe",),
        },
        "sync-mof-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=10),
            "args": ("mof",),
        },
        "sync-nbs-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=20),
            "args": ("nbs",),
        },
        "sync-pboc-survey-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=25),
            "args": ("pboc_survey",),
        },
        "sync-em-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=40),
            "args": ("em",),
        },
        # Derived analytics run after all source syncs complete.
        "sync-derived-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=9, minute=0),
            "args": ("derived",),
        },
        "sync-imf-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=8, minute=45),
            "args": ("imf",),
        },
        # WB and BIS run weekly (annual data + monthly/quarterly data with low churn).
        "sync-worldbank-weekly": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=9, minute=15, day_of_week="mon"),
            "args": ("worldbank",),
        },
        "sync-bis-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=9, minute=30),
            "args": ("bis",),
        },
        # OECD rate-limits aggressively (~30 req/min). Daily at 09:45 UTC,
        # after BIS finishes. Catalog stays small (~11 series) to fit one window.
        "sync-oecd-daily": {
            "task": "app.tasks.ingestion.sync_source_recent",
            "schedule": crontab(hour=9, minute=45),
            "args": ("oecd",),
        },
        # Yahoo disabled — geo-blocked from CN. Re-enable in `SEED_SOURCES`
        # and add a beat entry when running from a non-blocked region.
        # Alert scanner runs hourly on the half-hour — late enough that the
        # morning sync waves have populated fresh observations.
        "scan-alerts-hourly": {
            "task": "app.tasks.alerts.scan_alerts",
            "schedule": crontab(minute=30),
        },
        # Daily email digest lands at 14:00 UTC — after the morning sync waves
        # and the midday alert scan. Weekly digest Monday mornings.
        "send-daily-report": {
            "task": "app.tasks.reports.send_daily_report",
            "schedule": crontab(hour=14, minute=0),
        },
        "send-weekly-report": {
            "task": "app.tasks.reports.send_weekly_report",
            "schedule": crontab(hour=14, minute=0, day_of_week="mon"),
        },
    },
)

# Explicit include — autodiscover_tasks(["app.tasks"]) silently finds nothing
# (it searches for an app.tasks.tasks module that doesn't exist), leaving the
# worker "ready" but rejecting every task as unregistered.
celery_app.conf.update(
    include=[
        "app.tasks.ingestion",
        "app.tasks.alerts",
        "app.tasks.reports",
    ]
)
