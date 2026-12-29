import logging
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select

from app.config import get_settings
from app.db.base import get_async_session_factory
from app.db.models import CreditAccount, Job, JobOutbox
from app.logging import configure_logging
from app.metrics import (
    CREDIT_RESERVATIONS_OUTSTANDING,
    JOB_OLDEST_AGE_SECONDS,
    JOB_QUEUE_LENGTH,
    OUTBOX_PENDING_COUNT,
    WORKER_HEALTHY,
)
from app.routes import admin, credits, demo, generate, health, jobs, me
from app.security.headers import RequestContextAndSecurityMiddleware
from app.workers.heartbeat import get_active_worker_ids

logger = logging.getLogger(__name__)


async def _refresh_live_gauges() -> None:
    settings = get_settings()
    try:
        async with get_async_session_factory()() as db:
            queued_count = (
                await db.execute(select(func.count(Job.id)).where(Job.status == "queued"))
            ).scalar_one()
            oldest_created = (
                await db.execute(select(func.min(Job.created_at)).where(Job.status == "queued"))
            ).scalar_one()
            pending_outbox = (
                await db.execute(
                    select(func.count(JobOutbox.id)).where(JobOutbox.status == "pending")
                )
            ).scalar_one()
            total_reserved = (
                await db.execute(select(func.coalesce(func.sum(CreditAccount.reserved_balance), 0)))
            ).scalar_one()

        JOB_QUEUE_LENGTH.set(int(queued_count or 0))
        OUTBOX_PENDING_COUNT.set(int(pending_outbox or 0))
        CREDIT_RESERVATIONS_OUTSTANDING.set(int(total_reserved or 0))
        if oldest_created is not None:
            if oldest_created.tzinfo is None:
                oldest_created = oldest_created.replace(tzinfo=UTC)
            age = max(0.0, (datetime.now(UTC) - oldest_created).total_seconds())
            JOB_OLDEST_AGE_SECONDS.set(age)
        else:
            JOB_OLDEST_AGE_SECONDS.set(0.0)
    except Exception:
        logger.debug("gauge refresh skipped due to transient DB error")

    active_workers = get_active_worker_ids(settings.redis_url)
    WORKER_HEALTHY.set(1 if (active_workers is not None and len(active_workers) > 0) else 0)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    app = FastAPI(
        title="EDXSO Video-Ad Studio API (Fictional)",
        version=settings.app_version,
        docs_url=None if settings.app_env == "production" else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.app_env == "production" else "/api/openapi.json",
    )

    app.add_middleware(RequestContextAndSecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
    )

    @app.exception_handler(Exception)
    async def safe_unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        if isinstance(exc, HTTPException):
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        logger.exception("unhandled server error", extra={"path": request.url.path})
        return JSONResponse(
            status_code=500,
            content={
                "detail": "An internal error occurred. Reference X-Request-ID when reporting."
            },
        )

    app.include_router(health.router)
    app.include_router(me.router)
    app.include_router(generate.router)
    app.include_router(jobs.router)
    app.include_router(credits.router)
    app.include_router(demo.router)
    app.include_router(admin.router)

    if settings.metrics_enabled:

        @app.get("/metrics", include_in_schema=False)
        async def metrics() -> Response:
            await _refresh_live_gauges()
            return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
