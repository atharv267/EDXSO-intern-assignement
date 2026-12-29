from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.base import get_db, sync_session_scope
from app.db.models import AuditEvent
from app.domain.jobs import reconcile_stale_jobs_sync
from app.logging import request_id_ctx
from app.metrics import ADMIN_ACTIONS_TOTAL
from app.security.auth import AuthenticatedUser, require_admin
from app.workers.heartbeat import get_active_worker_ids

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/audit")
async def list_audit_events(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=500),
    admin: AuthenticatedUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    ADMIN_ACTIONS_TOTAL.labels(action="audit.read").inc()
    events = (
        (
            await db.execute(
                select(AuditEvent)
                .order_by(AuditEvent.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "id": ev.id,
                "actor_id": ev.actor_id,
                "actor_role": ev.actor_role,
                "action": ev.action,
                "target_type": ev.target_type,
                "target_id": ev.target_id,
                "request_id": ev.request_id,
                "metadata": ev.metadata_json,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in events
        ]
    }


@router.post("/reconcile")
async def trigger_manual_reconcile(
    dry_run: bool = Query(default=True),
    admin: AuthenticatedUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    ADMIN_ACTIONS_TOTAL.labels(action="reconcile.trigger").inc()
    active_workers = get_active_worker_ids(settings.redis_url)
    with sync_session_scope() as sync_db:
        actions = reconcile_stale_jobs_sync(
            sync_db,
            stale_queued_seconds=settings.job_stale_queued_seconds,
            stale_running_seconds=settings.job_stale_running_seconds,
            active_worker_ids=active_workers,
            dry_run=dry_run,
        )

    db.add(
        AuditEvent(
            actor_id=admin.id,
            actor_role=admin.role,
            action="admin.reconcile_triggered",
            target_type="system",
            target_id="reconciler",
            request_id=request_id_ctx.get(),
            metadata_json={"dry_run": dry_run, "candidate_count": len(actions)},
        )
    )
    await db.commit()
    return {"dry_run": dry_run, "actions": actions}
