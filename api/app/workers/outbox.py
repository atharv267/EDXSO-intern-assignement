"""Transactional outbox dispatcher: publishes committed Postgres jobs to Celery/Redis."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.base import sync_session_scope
from app.db.models import JobOutbox
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def dispatch_pending_batch(
    session: Session,
    publish_fn: Callable[[dict], None],
    *,
    batch_size: int = 50,
    max_attempts: int = 20,
) -> dict[str, int]:
    """Publish pending outbox rows to broker. Safe to retry when Redis is down."""
    now = _utcnow()
    rows = (
        session.execute(
            select(JobOutbox)
            .where(JobOutbox.status == "pending", JobOutbox.next_attempt_at <= now)
            .order_by(JobOutbox.created_at.asc())
            .limit(batch_size)
        )
        .scalars()
        .all()
    )

    published = 0
    deferred = 0
    for row in rows:
        try:
            publish_fn(row.payload)
            row.status = "published"
            row.published_at = _utcnow()
            row.last_error = None
            published += 1
        except Exception as exc:
            row.attempts += 1
            backoff_seconds = min(60, 2 ** min(row.attempts, 6))
            row.next_attempt_at = _utcnow() + timedelta(seconds=backoff_seconds)
            row.last_error = f"{type(exc).__name__}"[:120]
            if row.attempts >= max_attempts:
                row.status = "failed"
            deferred += 1
            logger.warning(
                "outbox dispatch deferred",
                extra={
                    "job_id": row.job_id,
                    "attempts": row.attempts,
                    "error_type": type(exc).__name__,
                },
            )
        session.commit()

    return {"published": published, "deferred": deferred}


def _publish_to_celery(payload: dict) -> None:
    celery_app.send_task(
        "app.workers.tasks.generate_video_task",
        kwargs={
            "job_id": payload["job_id"],
            "user_id": payload.get("user_id", ""),
            "request_id": payload.get("request_id", ""),
        },
        task_id=f"gen-{payload['job_id']}",
    )


@celery_app.task(name="app.workers.outbox.dispatch_pending_outbox", ignore_result=True)
def dispatch_pending_outbox() -> dict[str, int]:
    _ = get_settings()
    with sync_session_scope() as db:
        return dispatch_pending_batch(db, _publish_to_celery)
