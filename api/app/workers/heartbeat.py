import logging
import time

import redis

logger = logging.getLogger(__name__)

HEARTBEAT_KEY_PREFIX = "worker:hb:"


def record_worker_heartbeat(redis_url: str, worker_id: str, ttl_seconds: int = 45) -> bool:
    try:
        client = redis.Redis.from_url(redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
        client.set(f"{HEARTBEAT_KEY_PREFIX}{worker_id}", str(int(time.time())), ex=ttl_seconds)
        return True
    except Exception:
        logger.warning("failed to record worker heartbeat", extra={"worker_id": worker_id})
        return False


def get_active_worker_ids(redis_url: str) -> set[str] | None:
    """Return active worker IDs from Redis heartbeats, or None if Redis is unreachable."""
    try:
        client = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
            decode_responses=True,
        )
        ids: set[str] = set()
        for key in client.scan_iter(match=f"{HEARTBEAT_KEY_PREFIX}*", count=50):
            ids.add(key[len(HEARTBEAT_KEY_PREFIX) :])
        return ids
    except Exception:
        logger.debug("redis unavailable while reading worker heartbeats")
        return None
