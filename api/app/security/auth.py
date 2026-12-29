import logging
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.base import get_db
from app.db.models import AuditEvent, Profile
from app.logging import request_id_ctx, user_id_ctx
from app.metrics import AUTH_FAILURES_TOTAL

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    role: str
    display_name: str


def _extract_bearer_token(request: Request) -> str:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        AUTH_FAILURES_TOTAL.labels(status="401", reason="missing_token").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = auth_header[len("Bearer ") :].strip()
    if not token:
        AUTH_FAILURES_TOTAL.labels(status="401", reason="empty_token").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token


def verify_supabase_jwt(token: str, settings: Settings) -> dict:
    if not settings.supabase_jwt_secret:
        logger.error("jwt secret not configured; failing closed")
        AUTH_FAILURES_TOTAL.labels(status="401", reason="server_misconfig").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication service unavailable",
        )
    try:
        claims = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience=settings.supabase_jwt_audience,
            options={"require": ["sub", "exp", "aud"]},
        )
        return claims
    except jwt.ExpiredSignatureError:
        AUTH_FAILURES_TOTAL.labels(status="401", reason="expired_token").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except jwt.InvalidTokenError:
        AUTH_FAILURES_TOTAL.labels(status="401", reason="invalid_token").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    token = _extract_bearer_token(request)
    claims = verify_supabase_jwt(token, settings)
    subject = str(claims.get("sub", "")).strip()
    if not subject:
        AUTH_FAILURES_TOTAL.labels(status="401", reason="missing_sub").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        )

    # Always derive role from database profiles table — NEVER trust JWT user_metadata!
    result = await db.execute(select(Profile).where(Profile.id == subject))
    profile = result.scalar_one_or_none()
    if profile is None:
        AUTH_FAILURES_TOTAL.labels(status="401", reason="profile_not_found").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not provisioned",
        )

    user_id_ctx.set(profile.id)
    return AuthenticatedUser(id=profile.id, role=profile.role, display_name=profile.display_name)


async def require_admin(
    request: Request,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    if user.role != "admin":
        AUTH_FAILURES_TOTAL.labels(status="403", reason="admin_required").inc()
        db.add(
            AuditEvent(
                actor_id=user.id,
                actor_role=user.role,
                action="auth.admin_denied",
                target_type="route",
                target_id=request.url.path,
                request_id=request_id_ctx.get(),
                metadata_json={"method": request.method},
            )
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required",
        )
    return user
