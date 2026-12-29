"""Redis-backed fixed/sliding window rate limiter for API origin protection.

Compensates for Cloudflare Free plan's 1 IP-only rate limit rule (~10s window).
"""

import logging
import time
from collections import defaultdict, deque
from threading import Lock

import redis
from fastapi import HTTPException, Request, status

from app.config import Settings
from app.metrics import RATE_LIMIT_HITS_TOTAL

logger = logging.getLogger(__name__)


def get_client_ip(request: Request) -> str:
    # Prefer Cloudflare header when behind Tunnel, then proxy header, then socket peer
    cf_ip = request.headers.get("CF-Connecting-IP")
    if cf_ip:
        return cf_ip.strip()
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


class RateLimiter:
    def __init__(self, redis_url: str, *, allow_memory_fallback: bool = True) -> None:
        self._redis_url = redis_url
        self._allow_memory_fallback = allow_memory_fallback
        self._client: redis.Redis | None = None
        self._mem_lock = Lock()
        self._mem_windows: dict[str, deque[float]] = defaultdict(deque)

    def _get_redis(self) -> redis.Redis | None:
        if self._client is None:
            try:
                self._client = redis.Redis.from_url(
                    self._redis_url,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                    decode_responses=True,
                )
            except Exception:
                return None
        return self._client

    def check(self, *, scope: str, identifier: str, limit: int, window_seconds: int = 60) -> None:
        key = f"rl:{scope}:{identifier}"
        now = time.time()

        client = self._get_redis()
        if client is not None:
            try:
                pipe = client.pipeline()
                pipe.zremrangebyscore(key, 0, now - window_seconds)
                pipe.zadd(key, {f"{now:.6f}": now})
                pipe.zcard(key)
                pipe.expire(key, window_seconds + 5)
                _, _, count, _ = pipe.execute()
                if int(count) > limit:
                    RATE_LIMIT_HITS_TOTAL.labels(scope=scope).inc()
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please wait and retry.",
                        headers={"Retry-After": str(window_seconds)},
                    )
                return
            except HTTPException:
                raise
            except Exception as exc:
                if not self._allow_memory_fallback:
                    logger.warning("redis rate limiter unavailable", extra={"scope": scope})
                    return
                logger.debug(
                    "falling back to in-memory rate limiter",
                    extra={"error_type": type(exc).__name__},
                )

        # Process-local fallback (keeps API protected during brief Redis outage or unit tests)
        with self._mem_lock:
            q = self._mem_windows[key]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                RATE_LIMIT_HITS_TOTAL.labels(scope=scope).inc()
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait and retry.",
                    headers={"Retry-After": str(window_seconds)},
                )
            q.append(now)


_limiter: RateLimiter | None = None


def get_rate_limiter(settings: Settings) -> RateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = RateLimiter(settings.redis_url)
    return _limiter


def reset_rate_limiter() -> None:
    global _limiter
    _limiter = None
