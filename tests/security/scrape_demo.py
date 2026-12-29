"""Controlled scraping test strictly against our own fictional demo catalog.

Runs in-process via FastAPI ASGITransport (never touches external or third-party hosts).
Demonstrates BEFORE (rate limiting raised high / unthrottled) vs AFTER (API limit = 30 req/min/IP).
"""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[2] / "api"
sys.path.insert(0, str(API_DIR))

from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db.base import get_async_engine, reset_engines  # noqa: E402
from app.db.models import Base, DemoCatalogItem  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security.rate_limit import reset_rate_limiter  # noqa: E402


async def run_scenario(label: str, rate_limit_per_min: int, total_requests: int = 45) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        db_file = Path(tmp) / "scrape_demo.db"
        env_overrides = {
            "APP_ENV": "test",
            "DATABASE_URL": f"sqlite+aiosqlite:///{db_file.as_posix()}",
            "DATABASE_SYNC_URL": f"sqlite:///{db_file.as_posix()}",
            "REDIS_URL": "redis://127.0.0.1:6399/9",
            "SUPABASE_JWT_SECRET": "test-only-synthetic-jwt-secret-key-32bytes-min",
            "STORAGE_BACKEND": "local",
            "LOCAL_STORAGE_DIR": tmp,
            "RATE_LIMIT_DEMO_CATALOG_PER_MIN_IP": str(rate_limit_per_min),
        }
        import os

        old_env = {k: os.environ.get(k) for k in env_overrides}
        os.environ.update(env_overrides)
        get_settings.cache_clear()
        reset_engines()
        reset_rate_limiter()

        try:
            sync_engine = create_engine(f"sqlite:///{db_file.as_posix()}")
            Base.metadata.create_all(sync_engine)
            with sessionmaker(bind=sync_engine)() as s:
                for i in range(12):
                    s.add(
                        DemoCatalogItem(
                            slug=f"fictional-item-{i:02d}",
                            title=f"Fictional Demo Item {i}",
                            category="EdTech Demo",
                            summary="Synthetic catalog record for controlled scraping test.",
                            is_fictional=True,
                        )
                    )
                s.commit()

            app = create_app()
            status_counts: dict[int, int] = {}
            retry_after_seen = False
            items_extracted = 0

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as client:
                for i in range(total_requests):
                    resp = await client.get(
                        "/api/demo/catalog?limit=12",
                        headers={"User-Agent": "edxso-controlled-scraper-test/1.0", "X-Forwarded-For": "203.0.113.10"},
                    )
                    status_counts[resp.status_code] = status_counts.get(resp.status_code, 0) + 1
                    if resp.status_code == 200:
                        items_extracted += len(resp.json().get("items", []))
                    if resp.status_code == 429 and resp.headers.get("Retry-After"):
                        retry_after_seen = True

            await get_async_engine().dispose()
            sync_engine.dispose()
            return {
                "scenario": label,
                "configured_limit_per_min": rate_limit_per_min,
                "total_requests": total_requests,
                "status_counts": status_counts,
                "items_extracted": items_extracted,
                "retry_after_header_on_429": retry_after_seen,
            }
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            get_settings.cache_clear()
            reset_engines()
            reset_rate_limiter()


async def main() -> None:
    before = await run_scenario("BEFORE (effectively unthrottled)", rate_limit_per_min=1000, total_requests=45)
    after = await run_scenario("AFTER (API per-IP limit = 30/min)", rate_limit_per_min=30, total_requests=45)
    print(json.dumps({"before": before, "after": after}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
