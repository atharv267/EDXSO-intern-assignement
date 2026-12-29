import time
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.base import get_async_engine, reset_engines
from app.db.models import Base, CreditAccount, DemoCatalogItem, Profile
from app.main import create_app
from app.security.rate_limit import reset_rate_limiter

TEST_JWT_SECRET = "test-only-synthetic-jwt-secret-key-32bytes-min"
USER_A_ID = "11111111-1111-4111-8111-111111111111"
USER_B_ID = "22222222-2222-4222-8222-222222222222"
ADMIN_ID = "33333333-3333-4333-8333-333333333333"

# Minimal valid 1x1 PNG magic-byte header + valid bytes
VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make_jwt(
    sub: str,
    *,
    role_claim: str = "authenticated",
    user_metadata: dict | None = None,
    exp_offset: int = 3600,
    secret: str = TEST_JWT_SECRET,
) -> str:
    now = int(time.time())
    payload = {
        "sub": sub,
        "aud": "authenticated",
        "role": role_claim,
        "exp": now + exp_offset,
        "iat": now,
    }
    if user_metadata is not None:
        payload["user_metadata"] = user_metadata
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_edxso.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("DATABASE_SYNC_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv(
        "REDIS_URL", "redis://127.0.0.1:6399/9"
    )  # unreachable => tests memory fallback
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-only-server-secret-never-leak")
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("TURNSTILE_ENABLED", "false")
    monkeypatch.setenv("JOB_CREDIT_COST", "10")
    monkeypatch.setenv("JOB_SIM_FAILURE_RATE", "0.0")
    monkeypatch.setenv("RATE_LIMIT_GENERATE_PER_MIN_USER", "50")
    monkeypatch.setenv("RATE_LIMIT_GENERATE_PER_MIN_IP", "100")
    monkeypatch.setenv("SSE_POLL_INTERVAL_SECONDS", "0.05")
    monkeypatch.setenv("SSE_MAX_DURATION_SECONDS", "2.0")

    get_settings.cache_clear()
    reset_engines()
    reset_rate_limiter()

    sync_engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(sync_engine)
    Session = sessionmaker(bind=sync_engine)
    with Session() as s:
        s.add_all(
            [
                Profile(
                    id=USER_A_ID, display_name="Fictional User A", role="user", is_fictional=True
                ),
                Profile(
                    id=USER_B_ID, display_name="Fictional User B", role="user", is_fictional=True
                ),
                Profile(
                    id=ADMIN_ID, display_name="Fictional Admin", role="admin", is_fictional=True
                ),
                CreditAccount(user_id=USER_A_ID, balance=25, reserved_balance=0),
                CreditAccount(user_id=USER_B_ID, balance=50, reserved_balance=0),
                CreditAccount(user_id=ADMIN_ID, balance=100, reserved_balance=0),
                DemoCatalogItem(
                    slug="fictional-solar-lamp",
                    title="Fictional Solar Study Lamp",
                    category="EdTech Hardware",
                    summary="Synthetic test catalog item",
                    is_fictional=True,
                ),
            ]
        )
        s.commit()

    yield {
        "db_file": db_file,
        "sync_engine": sync_engine,
        "Session": Session,
        "storage_dir": storage_dir,
    }

    sync_engine.dispose()
    get_settings.cache_clear()
    reset_engines()
    reset_rate_limiter()


@pytest.fixture()
async def client(test_env):
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    engine = get_async_engine()
    await engine.dispose()
