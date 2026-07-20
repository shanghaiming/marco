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
    beat_schedule={
        # Daily full incremental sync at 06:00 UTC
        "sync-all-daily": {
            "task": "app.tasks.ingestion.sync_all_sources",
            "schedule": crontab(hour=6, minute=0),
        },
    },
)

celery_app.autodiscover_tasks(["app.tasks"])
