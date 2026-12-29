"""Atomic job & credit ledger service (async for FastAPI, sync for Celery/Beat)."""

import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, CreditAccount, CreditLedger, Job, JobOutbox
from app.domain.state_machine import TERMINAL_STATUSES, assert_legal_transition
from app.metrics import JOBS_RECONCILED_TOTAL, JOBS_TERMINAL_TOTAL

logger = logging.getLogger(__name__)


class InsufficientCreditsError(Exception):
    pass


class JobNotFoundError(Exception):
    pass


class CreditAccountMissingError(Exception):
    pass


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _lock_clause(bind_dialect_name: str) -> bool:
    return bind_dialect_name == "postgresql"


async def create_job_with_reserve_and_outbox(
    session: AsyncSession,
    *,
    user_id: str,
    idempotency_key: str,
    request_id: str,
    description: str,
    input_object_key: str,
    input_mime_type: str,
    input_size_bytes: int,
    credit_cost: int,
) -> tuple[Job, bool]:
    """Create job, reserve credits, and enqueue outbox row in ONE DB transaction.

    Returns (job, idempotent_replay).
    """
    existing = await session.execute(
        select(Job).where(Job.user_id == user_id, Job.idempotency_key == idempotency_key)
    )
    existing_job = existing.scalar_one_or_none()
    if existing_job is not None:
        return existing_job, True

    try:
        # Ensure account exists before attempting atomic conditional debit
        acct_exists = (
            await session.execute(
                select(CreditAccount.user_id).where(CreditAccount.user_id == user_id)
            )
        ).scalar_one_or_none()
        if acct_exists is None:
            raise CreditAccountMissingError(f"Credit account missing for user {user_id}")

        # Atomic conditional debit prevents TOCTOU overspend on every SQL engine
        # (including SQLite where FOR UPDATE is a no-op and Postgres under concurrency).
        debit_result = await session.execute(
            update(CreditAccount)
            .where(CreditAccount.user_id == user_id, CreditAccount.balance >= credit_cost)
            .values(
                balance=CreditAccount.balance - credit_cost,
                reserved_balance=CreditAccount.reserved_balance + credit_cost,
                updated_at=_utcnow(),
            )
        )
        if debit_result.rowcount != 1:
            await session.rollback()
            raise InsufficientCreditsError(f"Insufficient credits: need {credit_cost}")

        job = Job(
            id=str(uuid4()),
            user_id=user_id,
            idempotency_key=idempotency_key,
            request_id=request_id,
            status="queued",
            description=description,
            input_object_key=input_object_key,
            input_mime_type=input_mime_type,
            input_size_bytes=input_size_bytes,
            credit_cost=credit_cost,
            attempt_count=0,
        )
        session.add(job)
        await session.flush()

        ledger_entry = CreditLedger(
            user_id=user_id,
            job_id=job.id,
            entry_type="reserve",
            amount=credit_cost,
            reason="Reserved for video generation job",
            idempotency_key=f"reserve:{job.id}",
            created_by=user_id,
        )
        session.add(ledger_entry)

        # Outbox payload holds ONLY non-sensitive IDs (no prompts, no tokens, no PII)
        outbox = JobOutbox(
            job_id=job.id,
            event_type="job.generate",
            payload={
                "job_id": job.id,
                "user_id": user_id,
                "request_id": request_id,
            },
            status="pending",
            attempts=0,
            next_attempt_at=_utcnow(),
        )
        session.add(outbox)
        await session.commit()
        await session.refresh(job)
        return job, False
    except IntegrityError:
        await session.rollback()
        # Concurrent duplicate request with same (user_id, idempotency_key)
        existing_retry = await session.execute(
            select(Job).where(Job.user_id == user_id, Job.idempotency_key == idempotency_key)
        )
        replayed = existing_retry.scalar_one_or_none()
        if replayed is not None:
            return replayed, True
        raise


def start_job_sync(session: Session, *, job_id: str, worker_id: str) -> Job | None:
    """Atomically claim a queued job (or continue a retried running job).

    Returns None if the job is already in a terminal state (prevents duplicate execution).
    """
    use_for_update = _lock_clause(session.bind.dialect.name if session.bind else "")
    stmt = select(Job).where(Job.id == job_id)
    if use_for_update:
        stmt = stmt.with_for_update()

    job = session.execute(stmt).scalar_one_or_none()
    if job is None:
        raise JobNotFoundError(job_id)

    if job.status in TERMINAL_STATUSES:
        return None

    if job.status == "queued":
        assert_legal_transition(job.status, "running", job.id)
        job.status = "running"
        job.started_at = _utcnow()

    job.attempt_count += 1
    job.worker_id = worker_id
    job.updated_at = _utcnow()
    session.commit()
    session.refresh(job)
    return job


def complete_job_capture_sync(
    session: Session,
    *,
    job_id: str,
    output_object_key: str,
    worker_id: str,
) -> Job | None:
    """Atomically mark job succeeded and capture reserved credits ONCE."""
    use_for_update = _lock_clause(session.bind.dialect.name if session.bind else "")
    job_stmt = select(Job).where(Job.id == job_id)
    if use_for_update:
        job_stmt = job_stmt.with_for_update()

    job = session.execute(job_stmt).scalar_one_or_none()
    if job is None:
        raise JobNotFoundError(job_id)
    if job.status in TERMINAL_STATUSES:
        return None

    acct_stmt = select(CreditAccount).where(CreditAccount.user_id == job.user_id)
    if use_for_update:
        acct_stmt = acct_stmt.with_for_update()
    account = session.execute(acct_stmt).scalar_one()

    # Check existing capture ledger row for idempotency on redelivery
    already_captured = session.execute(
        select(CreditLedger).where(
            CreditLedger.job_id == job.id,
            CreditLedger.entry_type == "capture",
        )
    ).scalar_one_or_none()

    assert_legal_transition(job.status, "succeeded", job.id)
    job.status = "succeeded"
    job.output_object_key = output_object_key
    job.worker_id = worker_id
    job.error_code = None
    job.error_message = None
    job.finished_at = _utcnow()

    if already_captured is None:
        account.reserved_balance = max(0, account.reserved_balance - job.credit_cost)
        session.add(
            CreditLedger(
                user_id=job.user_id,
                job_id=job.id,
                entry_type="capture",
                amount=job.credit_cost,
                reason="Captured on successful video generation",
                idempotency_key=f"capture:{job.id}",
            )
        )

    session.commit()
    session.refresh(job)
    JOBS_TERMINAL_TOTAL.labels(status="succeeded").inc()
    return job


def fail_or_abandon_job_release_sync(
    session: Session,
    *,
    job_id: str,
    target_status: str,
    error_code: str,
    error_message: str,
    actor_role: str = "worker",
    reason: str = "Released reserved credits after failed generation",
    audit_action: str | None = None,
) -> Job | None:
    """Atomically transition job to failed/abandoned and release credits ONCE."""
    if target_status not in {"failed", "abandoned"}:
        raise ValueError(f"target_status must be failed or abandoned, got {target_status}")

    use_for_update = _lock_clause(session.bind.dialect.name if session.bind else "")
    job_stmt = select(Job).where(Job.id == job_id)
    if use_for_update:
        job_stmt = job_stmt.with_for_update()

    job = session.execute(job_stmt).scalar_one_or_none()
    if job is None:
        raise JobNotFoundError(job_id)
    if job.status in TERMINAL_STATUSES:
        return None

    acct_stmt = select(CreditAccount).where(CreditAccount.user_id == job.user_id)
    if use_for_update:
        acct_stmt = acct_stmt.with_for_update()
    account = session.execute(acct_stmt).scalar_one()

    already_released = session.execute(
        select(CreditLedger).where(
            CreditLedger.job_id == job.id,
            CreditLedger.entry_type.in_(["release", "refund"]),
        )
    ).scalar_one_or_none()
    already_captured = session.execute(
        select(CreditLedger).where(
            CreditLedger.job_id == job.id,
            CreditLedger.entry_type == "capture",
        )
    ).scalar_one_or_none()

    assert_legal_transition(job.status, target_status, job.id)
    job.status = target_status
    job.error_code = error_code[:64]
    job.error_message = error_message[:300]
    job.finished_at = _utcnow()

    released_amount = 0
    if already_released is None and already_captured is None:
        account.reserved_balance = max(0, account.reserved_balance - job.credit_cost)
        account.balance += job.credit_cost
        released_amount = job.credit_cost
        session.add(
            CreditLedger(
                user_id=job.user_id,
                job_id=job.id,
                entry_type="release",
                amount=job.credit_cost,
                reason=reason,
                idempotency_key=f"release:{job.id}",
            )
        )

    if audit_action:
        session.add(
            AuditEvent(
                actor_id=None,
                actor_role=actor_role,
                action=audit_action,
                target_type="job",
                target_id=job.id,
                request_id=job.request_id,
                metadata_json={
                    "target_status": target_status,
                    "error_code": error_code,
                    "credits_released": released_amount,
                },
            )
        )

    session.commit()
    session.refresh(job)
    JOBS_TERMINAL_TOTAL.labels(status=target_status).inc()
    return job


def reconcile_stale_jobs_sync(
    session: Session,
    *,
    stale_queued_seconds: int,
    stale_running_seconds: int,
    active_worker_ids: set[str] | None = None,
    dry_run: bool = False,
) -> list[dict]:
    """Find stuck queued/running jobs, mark abandoned, release credits, and audit every action."""
    now = _utcnow()
    queued_cutoff = now - timedelta(seconds=stale_queued_seconds)
    running_cutoff = now - timedelta(seconds=stale_running_seconds)

    candidates = (
        session.execute(select(Job).where(Job.status.in_(["queued", "running"]))).scalars().all()
    )

    actions: list[dict] = []
    for job in candidates:
        updated_at = _as_aware(job.updated_at)
        stale_reason: str | None = None

        if job.status == "queued" and updated_at < queued_cutoff:
            stale_reason = "stale_queued"
        elif job.status == "running":
            worker_dead = (
                active_worker_ids is not None
                and job.worker_id is not None
                and job.worker_id not in active_worker_ids
            )
            if updated_at < running_cutoff:
                stale_reason = "stale_running_timeout"
            elif worker_dead and (now - updated_at).total_seconds() >= min(
                stale_running_seconds, 10
            ):
                stale_reason = "worker_heartbeat_lost"

        if stale_reason is None:
            continue

        actions.append(
            {
                "job_id": job.id,
                "user_id": job.user_id,
                "previous_status": job.status,
                "reason": stale_reason,
                "credit_cost": job.credit_cost,
                "dry_run": dry_run,
            }
        )
        if dry_run:
            continue

        reconciled = fail_or_abandon_job_release_sync(
            session,
            job_id=job.id,
            target_status="abandoned",
            error_code=stale_reason.upper(),
            error_message="Job timed out and was closed automatically. Reserved credits were returned.",
            actor_role="reconciler",
            reason=f"Reconciler released credits ({stale_reason})",
            audit_action="job.reconciled",
        )
        if reconciled is not None:
            JOBS_RECONCILED_TOTAL.labels(reason=stale_reason).inc()
            logger.info(
                "reconciled stale job",
                extra={"job_id": job.id, "user_id": job.user_id, "reason": stale_reason},
            )

    return actions
