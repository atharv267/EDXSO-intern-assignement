import logging

import httpx
from fastapi import HTTPException, status

from app.config import Settings

logger = logging.getLogger(__name__)


async def verify_turnstile_token(token: str | None, remote_ip: str, settings: Settings) -> None:
    """Verify Cloudflare Turnstile token server-side; fail closed when enabled."""
    if not settings.turnstile_enabled:
        return
    if not token or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Bot verification challenge is required",
        )
    if not settings.turnstile_secret_key:
        logger.error("turnstile enabled without secret key; failing closed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Verification service unavailable",
        )
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                settings.turnstile_verify_url,
                data={
                    "secret": settings.turnstile_secret_key,
                    "response": token.strip(),
                    "remoteip": remote_ip,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception:
        logger.warning("turnstile verification request failed; failing closed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to verify challenge right now",
        ) from None

    if not payload.get("success", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bot verification failed",
        )
