import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.db.models import AuditEvent, CreditAccount, CreditLedger, Job, JobOutbox
from app.domain.jobs import (
    fail_or_abandon_job_release_sync,
    reconcile_stale_jobs_sync,
)
from app.domain.state_machine import IllegalStateTransitionError, assert_legal_transition
from app.workers.outbox import dispatch_pending_batch
from app.workers.tasks import compute_backoff_with_jitter, execute_generation_job
from tests.conftest import ADMIN_ID, USER_A_ID, VALID_PNG_BYTES, make_jwt


async def _post_generate(
    client, token: str, idem_key: str, description: str = "Fictional solar lamp ad"
):
    return await client.post(
        "/api/generate",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": idem_key},
        data={"description": description},
        files={"image": ("product.png", VALID_PNG_BYTES, "image/png")},
    )


async def test_duplicate_clicks_idempotent_no_double_charge(client, test_env):
    token = make_jwt(USER_A_ID)
    r1 = await _post_generate(client, token, "idem-dup-click-001")
    r2 = await _post_generate(client, token, "idem-dup-click-001")

    assert r1.status_code == 202
    assert r2.status_code == 202
    assert r1.json()["job_id"] == r2.json()["job_id"]
    assert r1.json()["idempotent_replay"] is False
    assert r2.json()["idempotent_replay"] is True

    with test_env["Session"]() as s:
        acct = s.execute(
            select(CreditAccount).where(CreditAccount.user_id == USER_A_ID)
        ).scalar_one()
        assert acct.balance == 15
        assert acct.reserved_balance == 10
        reserves = (
            s.execute(
                select(CreditLedger).where(
                    CreditLedger.job_id == r1.json()["job_id"],
                    CreditLedger.entry_type == "reserve",
                )
            )
            .scalars()
            .all()
        )
        assert len(reserves) == 1


async def test_concurrent_requests_never_overspend_or_double_charge(client, test_env):
    # User A starts with 25 credits; job cost = 10 => max 2 jobs succeed, never negative balance!
    token = make_jwt(USER_A_ID)
    same_key_results = await asyncio.gather(
        *[_post_generate(client, token, "idem-concurrent-same-1") for _ in range(4)]
    )
    assert all(r.status_code == 202 for r in same_key_results)
    assert len({r.json()["job_id"] for r in same_key_results}) == 1

    # Now balance is 15; fire 4 distinct keys concurrently => only 1 more can fit (total 2 jobs)
    distinct_results = await asyncio.gather(
        *[_post_generate(client, token, f"idem-concurrent-diff-{i}") for i in range(4)]
    )
    statuses = sorted(r.status_code for r in distinct_results)
    assert statuses.count(202) == 1
    assert statuses.count(402) == 3

    with test_env["Session"]() as s:
        acct = s.execute(
            select(CreditAccount).where(CreditAccount.user_id == USER_A_ID)
        ).scalar_one()
        assert acct.balance == 5
        assert acct.reserved_balance == 20
        assert acct.balance >= 0


async def test_redelivered_task_does_not_double_capture(client, test_env):
    token = make_jwt(USER_A_ID)
    resp = await _post_generate(client, token, "idem-redelivery-001")
    job_id = resp.json()["job_id"]

    res1 = execute_generation_job(
        job_id=job_id,
        worker_id="worker-1",
        simulate_sleep=False,
        forced_outcome="success",
    )
    res2 = execute_generation_job(
        job_id=job_id,
        worker_id="worker-2",
        simulate_sleep=False,
        forced_outcome="success",
    )
    assert res1["status"] == "succeeded"
    assert res2["skipped"] is True

    with test_env["Session"]() as s:
        acct = s.execute(
            select(CreditAccount).where(CreditAccount.user_id == USER_A_ID)
        ).scalar_one()
        assert acct.balance == 15
        assert acct.reserved_balance == 0
        captures = (
            s.execute(
                select(CreditLedger).where(
                    CreditLedger.job_id == job_id, CreditLedger.entry_type == "capture"
                )
            )
            .scalars()
            .all()
        )
        assert len(captures) == 1


async def test_worker_killed_mid_job_reconciled_and_credits_released(client, test_env):
    token = make_jwt(USER_A_ID)
    resp = await _post_generate(client, token, "idem-worker-kill-001")
    job_id = resp.json()["job_id"]

    # Simulate worker claimed the job then crashed (stale updated_at + missing heartbeat)
    with test_env["Session"]() as s:
        job = s.execute(select(Job).where(Job.id == job_id)).scalar_one()
        job.status = "running"
        job.worker_id = "dead-worker-99"
        job.started_at = datetime.now(UTC) - timedelta(seconds=60)
        job.updated_at = datetime.now(UTC) - timedelta(seconds=60)
        s.commit()

    with test_env["Session"]() as s:
        actions = reconcile_stale_jobs_sync(
            s,
            stale_queued_seconds=120,
            stale_running_seconds=180,
            active_worker_ids={"healthy-worker-1"},
            dry_run=False,
        )
        assert len(actions) == 1
        assert actions[0]["job_id"] == job_id
        assert actions[0]["reason"] == "worker_heartbeat_lost"

    # Second sweep must be a no-op (no double release)
    with test_env["Session"]() as s:
        actions_again = reconcile_stale_jobs_sync(
            s,
            stale_queued_seconds=120,
            stale_running_seconds=180,
            active_worker_ids={"healthy-worker-1"},
            dry_run=False,
        )
        assert actions_again == []

        job = s.execute(select(Job).where(Job.id == job_id)).scalar_one()
        acct = s.execute(
            select(CreditAccount).where(CreditAccount.user_id == USER_A_ID)
        ).scalar_one()
        releases = (
            s.execute(
                select(CreditLedger).where(
                    CreditLedger.job_id == job_id, CreditLedger.entry_type == "release"
                )
            )
            .scalars()
            .all()
        )
        audits = (
            s.execute(
                select(AuditEvent).where(
                    AuditEvent.target_id == job_id, AuditEvent.action == "job.reconciled"
                )
            )
            .scalars()
            .all()
        )

        assert job.status == "abandoned"
        assert acct.balance == 25
        assert acct.reserved_balance == 0
        assert len(releases) == 1
        assert len(audits) == 1


async def test_redis_outage_outbox_preserves_and_dispatches_job(client, test_env):
    token = make_jwt(USER_A_ID)
    resp = await _post_generate(client, token, "idem-redis-outage-001")
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    # First dispatch fails because Redis is down
    def broken_broker(payload: dict) -> None:
        raise ConnectionError("Redis unreachable")

    with test_env["Session"]() as s:
        result_down = dispatch_pending_batch(s, broken_broker)
        assert result_down == {"published": 0, "deferred": 1}
        outbox = s.execute(select(JobOutbox).where(JobOutbox.job_id == job_id)).scalar_one()
        assert outbox.status == "pending"
        assert outbox.attempts == 1
        # Push next_attempt_at back to simulate backoff elapsed when Redis returns
        outbox.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        s.commit()

    # Redis recovers => dispatcher publishes cleanly
    published_payloads: list[dict] = []

    def healthy_broker(payload: dict) -> None:
        published_payloads.append(payload)

    with test_env["Session"]() as s:
        result_up = dispatch_pending_batch(s, healthy_broker)
        assert result_up == {"published": 1, "deferred": 0}
        assert len(published_payloads) == 1
        assert published_payloads[0]["job_id"] == job_id
        # Verify outbox payload never contains prompts or tokens
        assert "INTERNAL_PROMPT" not in json.dumps(published_payloads[0])
        outbox = s.execute(select(JobOutbox).where(JobOutbox.job_id == job_id)).scalar_one()
        assert outbox.status == "published"


def test_illegal_state_transitions_rejected():
    with pytest.raises(IllegalStateTransitionError):
        assert_legal_transition("queued", "succeeded", "job-1")
    with pytest.raises(IllegalStateTransitionError):
        assert_legal_transition("succeeded", "failed", "job-1")
    with pytest.raises(IllegalStateTransitionError):
        assert_legal_transition("failed", "running", "job-1")
    with pytest.raises(IllegalStateTransitionError):
        assert_legal_transition("abandoned", "succeeded", "job-1")

    # Legal transitions pass
    assert_legal_transition("queued", "running", "job-1")
    assert_legal_transition("running", "succeeded", "job-1")
    assert_legal_transition("running", "failed", "job-1")
    assert_legal_transition("running", "abandoned", "job-1")


async def test_failed_job_releases_credits_and_backoff_bounded(client, test_env):
    token = make_jwt(USER_A_ID)
    resp = await _post_generate(client, token, "idem-fail-release-001")
    job_id = resp.json()["job_id"]

    with test_env["Session"]() as s:
        fail_or_abandon_job_release_sync(
            s,
            job_id=job_id,
            target_status="failed",
            error_code="GENERATION_FAILED",
            error_message="Generation could not be completed. Reserved credits were returned.",
            audit_action="job.failed_permanent",
        )
        acct = s.execute(
            select(CreditAccount).where(CreditAccount.user_id == USER_A_ID)
        ).scalar_one()
        assert acct.balance == 25
        assert acct.reserved_balance == 0

    d0 = compute_backoff_with_jitter(0, base_seconds=2.0, cap_seconds=30.0)
    d5 = compute_backoff_with_jitter(5, base_seconds=2.0, cap_seconds=30.0)
    assert 2.0 <= d0 <= 2.7
    assert 30.0 <= d5 <= 40.5


async def test_sse_stream_and_admin_reconcile(client, test_env):
    token_a = make_jwt(USER_A_ID)
    token_admin = make_jwt(ADMIN_ID)
    resp = await _post_generate(client, token_a, "idem-sse-stream-001")
    job_id = resp.json()["job_id"]

    execute_generation_job(
        job_id=job_id,
        worker_id="worker-sse",
        simulate_sleep=False,
        forced_outcome="success",
    )

    sse = await client.get(
        f"/api/jobs/{job_id}/events", headers={"Authorization": f"Bearer {token_a}"}
    )
    assert sse.status_code == 200
    assert "text/event-stream" in sse.headers["content-type"]
    assert "event: status" in sse.text
    assert '"status": "succeeded"' in sse.text

    # Admin dry-run reconcile works and is audited
    rec = await client.post(
        "/api/admin/reconcile?dry_run=true", headers={"Authorization": f"Bearer {token_admin}"}
    )
    assert rec.status_code == 200
    audit = await client.get("/api/admin/audit", headers={"Authorization": f"Bearer {token_admin}"})
    assert audit.status_code == 200
    assert any(ev["action"] == "admin.reconcile_triggered" for ev in audit.json()["items"])
