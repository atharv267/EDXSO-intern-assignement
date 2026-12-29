import hashlib
import hmac
import time
from pathlib import Path
from typing import Protocol

import httpx

from app.config import Settings

# Minimal valid-header synthetic placeholder bytes (replaced by ffmpeg-generated MP4 in Docker build
# when ffmpeg is present; clearly marked fictional demo content).
_FALLBACK_PLACEHOLDER_MP4 = (
    b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2avc1mp41"
    b"\x00\x00\x00\x08free"
    b"EDXSO-FICTIONAL-PLACEHOLDER-VIDEO-NOT-A-REAL-AD"
)


def load_placeholder_video_bytes() -> bytes:
    asset_path = Path(__file__).resolve().parents[2] / "assets" / "placeholder.mp4"
    if asset_path.is_file():
        return asset_path.read_bytes()
    return _FALLBACK_PLACEHOLDER_MP4


class StorageBackend(Protocol):
    def upload(self, bucket: str, object_key: str, data: bytes, content_type: str) -> None: ...
    def create_signed_url(self, bucket: str, object_key: str, ttl_seconds: int) -> str: ...
    def exists(self, bucket: str, object_key: str) -> bool: ...


class SupabaseStorageClient:
    """Private Supabase Storage client using server-only service-role key."""

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.supabase_url.rstrip("/")
        self._service_key = settings.supabase_service_role_key

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._service_key}",
            "apikey": self._service_key,
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def upload(self, bucket: str, object_key: str, data: bytes, content_type: str) -> None:
        url = f"{self._base_url}/storage/v1/object/{bucket}/{object_key}"
        headers = self._headers(content_type)
        headers["x-upsert"] = "true"
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, content=data, headers=headers)
            resp.raise_for_status()

    def create_signed_url(self, bucket: str, object_key: str, ttl_seconds: int) -> str:
        url = f"{self._base_url}/storage/v1/object/sign/{bucket}/{object_key}"
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                url, json={"expiresIn": ttl_seconds}, headers=self._headers("application/json")
            )
            resp.raise_for_status()
            signed_path = resp.json()["signedURL"]
            # Return path relative to public origin when proxied, or Supabase storage path
            if signed_path.startswith("http://") or signed_path.startswith("https://"):
                return signed_path
            return f"{self._base_url}/storage/v1{signed_path}"

    def exists(self, bucket: str, object_key: str) -> bool:
        url = f"{self._base_url}/storage/v1/object/info/{bucket}/{object_key}"
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url, headers=self._headers())
            return resp.status_code == 200


class LocalStorageClient:
    """Local filesystem private storage for unit/integration tests and offline dev."""

    def __init__(self, root_dir: str, signing_secret: str) -> None:
        self._root = Path(root_dir)
        self._secret = signing_secret.encode("utf-8") or b"local-dev-only-signing-key"

    def _resolve_safe(self, bucket: str, object_key: str) -> Path:
        target = (self._root / bucket / object_key).resolve()
        root_resolved = (self._root / bucket).resolve()
        if not str(target).startswith(str(root_resolved)):
            raise ValueError("Invalid storage object path")
        return target

    def upload(self, bucket: str, object_key: str, data: bytes, content_type: str) -> None:
        target = self._resolve_safe(bucket, object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def create_signed_url(self, bucket: str, object_key: str, ttl_seconds: int) -> str:
        exp = int(time.time()) + ttl_seconds
        msg = f"{bucket}:{object_key}:{exp}".encode()
        sig = hmac.new(self._secret, msg, hashlib.sha256).hexdigest()
        return f"/api/jobs/files/{bucket}/{object_key}?exp={exp}&sig={sig}"

    def verify_signed_token(self, bucket: str, object_key: str, exp: int, sig: str) -> bool:
        if exp < int(time.time()):
            return False
        msg = f"{bucket}:{object_key}:{exp}".encode()
        expected = hmac.new(self._secret, msg, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)

    def read_bytes(self, bucket: str, object_key: str) -> bytes:
        return self._resolve_safe(bucket, object_key).read_bytes()

    def exists(self, bucket: str, object_key: str) -> bool:
        return self._resolve_safe(bucket, object_key).is_file()


def get_storage_client(settings: Settings) -> StorageBackend:
    if settings.storage_backend == "local":
        return LocalStorageClient(
            settings.local_storage_dir, settings.supabase_jwt_secret or "local-dev"
        )
    return SupabaseStorageClient(settings)
