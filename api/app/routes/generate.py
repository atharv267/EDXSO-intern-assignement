import logging
import re
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.base import get_db
from app.domain.jobs import (
    CreditAccountMissingError,
    InsufficientCreditsError,
    create_job_with_reserve_and_outbox,
)
from app.domain.pricing import compute_job_credit_cost
from app.domain.storage import get_storage_client
from app.logging import job_id_ctx, request_id_ctx
from app.metrics import JOBS_CREATED_TOTAL
from app.security.auth import AuthenticatedUser, get_current_user
from app.security.rate_limit import get_client_ip, get_rate_limiter
from app.security.turnstile import verify_turnstile_token
from app.security.uploads import validate_image_upload

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["generate"])

_IDEMPOTENCY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
async def generate_video(
    request: Request,
    description: str = Form(..., min_length=3, max_length=500),
    image: UploadFile = File(...),
    turnstile_token: str | None = Form(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not idempotency_key or not _IDEMPOTENCY_PATTERN.match(idempotency_key.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid Idempotency-Key header (8-128 chars) is required",
        )
    idem_key = idempotency_key.strip()

    client_ip = get_client_ip(request)
    limiter = get_rate_limiter(settings)
    limiter.check(
        scope="generate_user",
        identifier=user.id,
        limit=settings.rate_limit_generate_per_min_user,
        window_seconds=60,
    )
    limiter.check(
        scope="generate_ip",
        identifier=client_ip,
        limit=settings.rate_limit_generate_per_min_ip,
        window_seconds=60,
    )

    await verify_turnstile_token(turnstile_token, client_ip, settings)

    raw_bytes = await image.read(settings.max_upload_bytes + 1)
    validated = validate_image_upload(raw_bytes, settings.max_upload_bytes)

    cleaned_description = " ".join(description.strip().split())
    if len(cleaned_description) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Product description must be at least 3 characters",
        )

    object_key = f"{user.id}/{uuid4()}{validated.extension}"
    storage = get_storage_client(settings)
    storage.upload(
        settings.supabase_storage_bucket_assets,
        object_key,
        validated.content,
        validated.detected_mime,
    )

    credit_cost = compute_job_credit_cost(settings)
    req_id = request_id_ctx.get()

    try:
        job, replayed = await create_job_with_reserve_and_outbox(
            db,
            user_id=user.id,
            idempotency_key=idem_key,
            request_id=req_id,
            description=cleaned_description,
            input_object_key=object_key,
            input_mime_type=validated.detected_mime,
            input_size_bytes=validated.size_bytes,
            credit_cost=credit_cost,
        )
    except InsufficientCreditsError:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Insufficient credits to start this generation",
        ) from None
    except CreditAccountMissingError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Credit account is not provisioned",
        ) from None

    job_id_ctx.set(job.id)
    JOBS_CREATED_TOTAL.labels(idempotent_replay=str(replayed).lower()).inc()
    logger.info(
        "job accepted",
        extra={
            "job_id": job.id,
            "user_id": user.id,
            "idempotent_replay": replayed,
            "status": job.status,
        },
    )

    return {
        "job_id": job.id,
        "status": job.status,
        "credit_cost": job.credit_cost,
        "idempotent_replay": replayed,
        "request_id": req_id,
    }
