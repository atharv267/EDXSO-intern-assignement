import logging

from app.config import get_settings
from app.db.base import sync_session_scope
from app.domain.jobs import reconcile_stale_jobs_sync
from app.workers.celery_app import celery_app
from app.workers.heartbeat import get_active_worker_ids

logger = logging.getLogger(__name__)


@celery_app.task(name="app.workers.reconciler.run_reconciliation", ignore_result=True)
def run_reconciliation() -> list[dict]:
    settings = get_settings()
    active_workers = get_active_worker_ids(settings.redis_url)
    with sync_session_scope() as db:
        actions = reconcile_stale_jobs_sync(
            db,
            stale_queued_seconds=settings.job_stale_queued_seconds,
            stale_running_seconds=settings.job_stale_running_seconds,
            active_worker_ids=active_workers,
            dry_run=False,
        )
    if actions:
        logger.info("reconciliation sweep complete", extra={"reconciled_count": len(actions)})
    return actions
