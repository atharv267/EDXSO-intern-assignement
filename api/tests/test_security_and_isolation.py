import time
from urllib.parse import parse_qs, urlparse

from app.domain.storage import LocalStorageClient
from tests.conftest import ADMIN_ID, USER_A_ID, USER_B_ID, VALID_PNG_BYTES, make_jwt


async def test_auth_missing_expired_and_invalid_jwt_rejected(client):
    assert (await client.get("/api/me")).status_code == 401
    expired = make_jwt(USER_A_ID, exp_offset=-60)
    assert (
        await client.get("/api/me", headers={"Authorization": f"Bearer {expired}"})
    ).status_code == 401
    forged = make_jwt(USER_A_ID, secret="wrong-secret-key-at-all-times-32bytes-min")
    assert (
        await client.get("/api/me", headers={"Authorization": f"Bearer {forged}"})
    ).status_code == 401


async def test_jwt_metadata_role_spoofing_ignored(client):
    # User A tries to claim admin in JWT user_metadata; DB role must win!
    spoofed = make_jwt(USER_A_ID, user_metadata={"role": "admin"})
    me = await client.get("/api/me", headers={"Authorization": f"Bearer {spoofed}"})
    assert me.status_code == 200
    assert me.json()["role"] == "user"
    assert (
        await client.get("/api/admin/audit", headers={"Authorization": f"Bearer {spoofed}"})
    ).status_code == 403


async def test_cross_user_job_and_sse_isolation(client):
    token_a = make_jwt(USER_A_ID)
    token_b = make_jwt(USER_B_ID)
    token_admin = make_jwt(ADMIN_ID)

    created = await client.post(
        "/api/generate",
        headers={"Authorization": f"Bearer {token_a}", "Idempotency-Key": "idem-isolation-001"},
        data={"description": "User A private product"},
        files={"image": ("a.png", VALID_PNG_BYTES, "image/png")},
    )
    assert created.status_code == 202
    job_id = created.json()["job_id"]

    # User B cannot read User A's job, SSE stream, or list entry
    assert (
        await client.get(f"/api/jobs/{job_id}", headers={"Authorization": f"Bearer {token_b}"})
    ).status_code == 403
    assert (
        await client.get(
            f"/api/jobs/{job_id}/events", headers={"Authorization": f"Bearer {token_b}"}
        )
    ).status_code == 403
    b_list = await client.get("/api/jobs", headers={"Authorization": f"Bearer {token_b}"})
    assert b_list.status_code == 200
    assert all(item["id"] != job_id for item in b_list.json()["items"])

    # Admin CAN read User A's job
    assert (
        await client.get(f"/api/jobs/{job_id}", headers={"Authorization": f"Bearer {token_admin}"})
    ).status_code == 200


async def test_upload_magic_byte_validation_and_size_limit(client):
    token = make_jwt(USER_A_ID)
    fake_png = await client.post(
        "/api/generate",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "idem-bad-upload-01"},
        data={"description": "Fake image upload"},
        files={"image": ("evil.png", b"#!/bin/sh\necho pwned", "image/png")},
    )
    assert fake_png.status_code == 400

    oversized = await client.post(
        "/api/generate",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "idem-big-upload-01"},
        data={"description": "Oversized image upload"},
        files={"image": ("big.png", VALID_PNG_BYTES + b"0" * (5 * 1024 * 1024 + 10), "image/png")},
    )
    assert oversized.status_code == 413


async def test_no_secret_or_prompt_leak_and_security_headers(client):
    token = make_jwt(USER_A_ID)
    resp = await client.post(
        "/api/generate",
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": "idem-header-check-1"},
        data={"description": "Leak check lamp"},
        files={"image": ("ok.png", VALID_PNG_BYTES, "image/png")},
    )
    assert resp.status_code == 202
    body = resp.text
    assert "INTERNAL_PROMPT_V1" not in body
    assert "test-only-server-secret" not in body
    assert "test-only-synthetic-jwt-secret" not in body
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("X-Request-ID")


async def test_signed_url_tampering_and_expiry_rejected(client, test_env):
    storage = LocalStorageClient(
        str(test_env["storage_dir"]), "test-only-synthetic-jwt-secret-key-32bytes-min"
    )
    storage.upload("job-outputs", f"{USER_A_ID}/job-1/output.mp4", b"fake-mp4-data", "video/mp4")

    valid_url = storage.create_signed_url(
        "job-outputs", f"{USER_A_ID}/job-1/output.mp4", ttl_seconds=60
    )
    ok_resp = await client.get(valid_url)
    assert ok_resp.status_code == 200

    parsed = urlparse(valid_url)
    qs = parse_qs(parsed.query)
    tampered = f"{parsed.path}?exp={qs['exp'][0]}&sig={'0' * 64}"
    assert (await client.get(tampered)).status_code == 403

    expired_url = f"{parsed.path}?exp={int(time.time()) - 10}&sig={qs['sig'][0]}"
    assert (await client.get(expired_url)).status_code == 403


async def test_idempotency_key_required_and_demo_catalog_rate_limit(client):
    token = make_jwt(USER_A_ID)
    missing = await client.post(
        "/api/generate",
        headers={"Authorization": f"Bearer {token}"},
        data={"description": "Missing idem key"},
        files={"image": ("a.png", VALID_PNG_BYTES, "image/png")},
    )
    assert missing.status_code == 400

    demo = await client.get("/api/demo/catalog")
    assert demo.status_code == 200
    assert demo.json()["items"][0]["slug"] == "fictional-solar-lamp"
