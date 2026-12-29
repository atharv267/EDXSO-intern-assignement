from celery import Celery

from app.config import get_settings
from app.logging import configure_logging

settings = get_settings()
configure_logging()

celery_app = Celery(
    "edxso_video_ad",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.tasks",
        "app.workers.outbox",
        "app.workers.reconciler",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    # Reliability: acknowledge only AFTER task completes or fails safely
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_soft_time_limit=settings.job_soft_time_limit_seconds,
    task_time_limit=settings.job_hard_time_limit_seconds,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 300},
    beat_schedule={
        "dispatch-outbox": {
            "task": "app.workers.outbox.dispatch_pending_outbox",
            "schedule": float(settings.outbox_poll_interval_seconds),
        },
        "reconcile-stale-jobs": {
            "task": "app.workers.reconciler.run_reconciliation",
            "schedule": float(settings.reconciler_interval_seconds),
        },
    },
)
