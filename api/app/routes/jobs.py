import asyncio
import json
import time
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.base import get_async_session_factory, get_db
from app.db.models import Job
from app.domain.state_machine import TERMINAL_STATUSES
from app.domain.storage import LocalStorageClient, get_storage_client
from app.logging import job_id_ctx
from app.metrics import AUTH_FAILURES_TOTAL
from app.security.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _serialize_job(job: Job, settings: Settings, *, include_signed_url: bool = True) -> dict:
    output_url: str | None = None
    if include_signed_url and job.status == "succeeded" and job.output_object_key:
        storage = get_storage_client(settings)
        output_url = storage.create_signed_url(
            settings.supabase_storage_bucket_outputs,
            job.output_object_key,
            settings.signed_url_ttl_seconds,
        )

    return {
        "id": job.id,
        "user_id": job.user_id,
        "status": job.status,
        "description": job.description,
        "credit_cost": job.credit_cost,
        "attempt_count": job.attempt_count,
        "output_url": output_url,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "request_id": job.request_id,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
    }


def _assert_job_access(job: Job, user: AuthenticatedUser) -> None:
    if job.user_id != user.id and user.role != "admin":
        AUTH_FAILURES_TOTAL.labels(status="403", reason="job_ownership_denied").inc()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this job",
        )


@router.get("/files/{bucket}/{object_key:path}")
async def serve_local_signed_file(
    bucket: str,
    object_key: str,
    exp: int = Query(...),
    sig: str = Query(...),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Only active when STORAGE_BACKEND=local (tests/offline dev)."""
    if settings.storage_backend != "local":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if bucket not in {
        settings.supabase_storage_bucket_assets,
        settings.supabase_storage_bucket_outputs,
    }:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid bucket")

    client = LocalStorageClient(
        settings.local_storage_dir, settings.supabase_jwt_secret or "local-dev"
    )
    if not client.verify_signed_token(bucket, object_key, exp, sig):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired link")
    if not client.exists(bucket, object_key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    media_type = (
        "video/mp4"
        if bucket == settings.supabase_storage_bucket_outputs
        else "application/octet-stream"
    )
    return Response(
        content=client.read_bytes(bucket, object_key),
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=60"},
    )


@router.get("")
async def list_jobs(
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=500),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    stmt = select(Job).order_by(Job.created_at.desc()).limit(limit).offset(offset)
    if user.role != "admin":
        stmt = stmt.where(Job.user_id == user.id)
    rows = (await db.execute(stmt)).scalars().all()
    return {
        "items": [_serialize_job(job, settings, include_signed_url=False) for job in rows],
        "limit": limit,
        "offset": offset,
    }


@router.get("/{job_id}")
async def get_job(
    job_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    job = (await db.execute(select(Job).where(Job.id == str(job_id)))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    _assert_job_access(job, user)
    job_id_ctx.set(job.id)
    return _serialize_job(job, settings)


@router.get("/{job_id}/events")
async def stream_job_events(
    job_id: UUID,
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    job = (await db.execute(select(Job).where(Job.id == str(job_id)))).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    _assert_job_access(job, user)

    target_job_id = job.id
    session_factory = get_async_session_factory()

    async def event_stream():
        last_status: str | None = None
        started = time.monotonic()
        while True:
            if await request.is_disconnected():
                break
            if time.monotonic() - started > settings.sse_max_duration_seconds:
                yield "event: timeout\ndata: {}\n\n"
                break

            async with session_factory() as poll_db:
                current = (
                    await poll_db.execute(select(Job).where(Job.id == target_job_id))
                ).scalar_one_or_none()

            if current is None:
                yield 'event: error\ndata: {"detail":"Job not found"}\n\n'
                break

            if current.status != last_status:
                last_status = current.status
                payload = _serialize_job(current, settings)
                yield f"event: status\ndata: {json.dumps(payload)}\n\n"
            else:
                yield ": keepalive\n\n"

            if current.status in TERMINAL_STATUSES:
                break

            await asyncio.sleep(settings.sse_poll_interval_seconds)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
