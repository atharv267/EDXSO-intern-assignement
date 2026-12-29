import logging
import os
import random
import socket
import time

from celery.exceptions import SoftTimeLimitExceeded

from app.config import get_settings
from app.db.base import sync_session_scope
from app.domain.jobs import (
    JobNotFoundError,
    complete_job_capture_sync,
    fail_or_abandon_job_release_sync,
    start_job_sync,
)
from app.domain.prompts import build_generation_prompt
from app.domain.storage import get_storage_client, load_placeholder_video_bytes
from app.logging import job_id_ctx, request_id_ctx, user_id_ctx
from app.workers.celery_app import celery_app
from app.workers.heartbeat import record_worker_heartbeat

logger = logging.getLogger(__name__)


class TransientGenerationError(Exception):
    """Raised for retryable transient errors (timeout/network flake)."""


class PermanentGenerationError(Exception):
    """Raised for non-retryable errors; credits are released immediately."""


def compute_backoff_with_jitter(
    attempt: int, base_seconds: float = 2.0, cap_seconds: float = 30.0
) -> float:
    exp_delay = min(cap_seconds, base_seconds * (2 ** max(0, attempt)))
    jitter = random.uniform(0.0, exp_delay * 0.35)
    return round(exp_delay + jitter, 3)


def execute_generation_job(
    *,
    job_id: str,
    worker_id: str,
    request_id: str = "",
    user_id: str = "",
    simulate_sleep: bool = True,
    forced_outcome: str | None = None,  # tests only: "success" | "transient" | "permanent"
) -> dict:
    """Core job execution shared by Celery task and deterministic fault tests."""
    settings = get_settings()
    req_tok = request_id_ctx.set(request_id)
    job_tok = job_id_ctx.set(job_id)
    usr_tok = user_id_ctx.set(user_id)

    try:
        record_worker_heartbeat(
            settings.redis_url, worker_id, settings.worker_heartbeat_ttl_seconds
        )

        with sync_session_scope() as db:
            job = start_job_sync(db, job_id=job_id, worker_id=worker_id)

        if job is None:
            logger.info("skipping redelivered terminal job", extra={"job_id": job_id})
            return {"job_id": job_id, "skipped": True}

        user_id_ctx.set(job.user_id)
        if not request_id and job.request_id:
            request_id_ctx.set(job.request_id)

        # Prompt assembled strictly server-side; NEVER logged or returned to clients
        _internal_prompt = build_generation_prompt(job.description)
        _ = _internal_prompt

        if simulate_sleep:
            total_sleep = random.uniform(settings.job_sim_min_seconds, settings.job_sim_max_seconds)
            elapsed = 0.0
            step = min(10.0, max(0.5, total_sleep / 4.0))
            while elapsed < total_sleep:
                chunk = min(step, total_sleep - elapsed)
                time.sleep(chunk)
                elapsed += chunk
                record_worker_heartbeat(
                    settings.redis_url, worker_id, settings.worker_heartbeat_ttl_seconds
                )

        if forced_outcome == "transient":
            raise TransientGenerationError("Simulated transient renderer interruption")
        if forced_outcome == "permanent":
            raise PermanentGenerationError("Simulated invalid product media composition")

        if forced_outcome is None and random.random() < settings.job_sim_failure_rate:
            # 50/50 split between transient (retryable) and permanent failure for realistic metrics
            if random.random() < 0.5:
                raise TransientGenerationError("Simulated transient render timeout")
            raise PermanentGenerationError("Simulated render pipeline rejection")

        output_key = f"{job.user_id}/{job.id}/output.mp4"
        storage = get_storage_client(settings)
        storage.upload(
            settings.supabase_storage_bucket_outputs,
            output_key,
            load_placeholder_video_bytes(),
            "video/mp4",
        )

        with sync_session_scope() as db:
            completed = complete_job_capture_sync(
                db,
                job_id=job.id,
                output_object_key=output_key,
                worker_id=worker_id,
            )

        logger.info(
            "job succeeded and credits captured",
            extra={"job_id": job.id, "user_id": job.user_id, "worker_id": worker_id},
        )
        return {"job_id": job.id, "status": completed.status if completed else "terminal"}

    finally:
        request_id_ctx.reset(req_tok)
        job_id_ctx.reset(job_tok)
        user_id_ctx.reset(usr_tok)


@celery_app.task(
    bind=True,
    name="app.workers.tasks.generate_video_task",
    acks_late=True,
    reject_on_worker_lost=True,
)
def generate_video_task(self, job_id: str, user_id: str = "", request_id: str = "") -> dict:
    settings = get_settings()
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    try:
        return execute_generation_job(
            job_id=job_id,
            worker_id=worker_id,
            request_id=request_id,
            user_id=user_id,
            simulate_sleep=True,
        )
    except JobNotFoundError:
        logger.warning("task received for unknown job", extra={"job_id": job_id})
        return {"job_id": job_id, "status": "missing"}
    except TransientGenerationError as exc:
        if self.request.retries < settings.job_max_retries:
            countdown = compute_backoff_with_jitter(self.request.retries)
            logger.warning(
                "retrying transient job error",
                extra={
                    "job_id": job_id,
                    "retry": self.request.retries + 1,
                    "countdown_s": countdown,
                },
            )
            raise self.retry(exc=exc, countdown=countdown, max_retries=settings.job_max_retries)
        with sync_session_scope() as db:
            fail_or_abandon_job_release_sync(
                db,
                job_id=job_id,
                target_status="failed",
                error_code="TRANSIENT_EXHAUSTED",
                error_message="Generation timed out after retries. Reserved credits were returned.",
                actor_role="worker",
                audit_action="job.failed_retries_exhausted",
            )
        return {"job_id": job_id, "status": "failed"}
    except SoftTimeLimitExceeded:
        with sync_session_scope() as db:
            fail_or_abandon_job_release_sync(
                db,
                job_id=job_id,
                target_status="failed",
                error_code="TIME_LIMIT_EXCEEDED",
                error_message="Generation exceeded processing time limit. Reserved credits were returned.",
                actor_role="worker",
                audit_action="job.soft_time_limit",
            )
        return {"job_id": job_id, "status": "failed"}
    except PermanentGenerationError:
        with sync_session_scope() as db:
            fail_or_abandon_job_release_sync(
                db,
                job_id=job_id,
                target_status="failed",
                error_code="GENERATION_FAILED",
                error_message="Generation could not be completed. Reserved credits were returned.",
                actor_role="worker",
                audit_action="job.failed_permanent",
            )
        return {"job_id": job_id, "status": "failed"}
