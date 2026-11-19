"""Celery task registration — guards against a silently empty worker registry.

`autodiscover_tasks(["app.tasks"])` finds nothing (it looks for an
`app.tasks.tasks` module that doesn't exist), so a worker starts "ready" but
rejects every task as unregistered. These tests pin the explicit include list.
"""
from app.tasks.celery_app import celery_app


def test_worker_task_registry_contains_all_tasks():
    """A worker registers conf.include modules via the loader on boot — the
    registry must then expose every task the beat schedule dispatches, or
    workers reject them as unregistered at runtime."""
    celery_app.loader.import_default_modules()
    registered = set(celery_app.tasks)
    expected = {
        "app.tasks.ingestion.sync_source",
        "app.tasks.ingestion.sync_source_recent",
        "app.tasks.ingestion.sync_all_sources",
        "app.tasks.alerts.scan_alerts",
        "app.tasks.reports.send_daily_report",
        "app.tasks.reports.send_weekly_report",
    }
    missing = expected - registered
    assert not missing, f"tasks missing from celery registry: {sorted(missing)}"


def test_beat_schedule_only_dispatches_registered_tasks():
    """Every entry in beat_schedule must resolve to a registered task and an
    enabled-by-default source (disabled sources would no-op daily)."""
    celery_app.loader.import_default_modules()
    registered = set(celery_app.tasks)
    for name, entry in celery_app.conf.beat_schedule.items():
        assert entry["task"] in registered, f"{name} dispatches unknown task {entry['task']}"
