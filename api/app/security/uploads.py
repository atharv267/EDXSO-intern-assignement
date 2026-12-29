from dataclasses import dataclass

from fastapi import HTTPException, status

ALLOWED_IMAGE_TYPES: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
}


@dataclass(frozen=True)
class ValidatedUpload:
    content: bytes
    detected_mime: str
    extension: str
    size_bytes: int


def detect_image_mime(data: bytes) -> str | None:
    """Sniff image format from magic bytes only (never trust client filename or header)."""
    if len(data) < 12:
        return None
    # PNG: 89 50 4E 47 0D 0A 1A 0A
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    # JPEG: FF D8 FF
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    # WebP: RIFF....WEBP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image_upload(data: bytes, max_bytes: int) -> ValidatedUpload:
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded image exceeds {max_bytes // (1024 * 1024)} MiB limit",
        )
    detected_mime = detect_image_mime(data)
    if detected_mime is None or detected_mime not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only valid PNG, JPEG, or WebP images are accepted",
        )
    return ValidatedUpload(
        content=data,
        detected_mime=detected_mime,
        extension=ALLOWED_IMAGE_TYPES[detected_mime],
        size_bytes=len(data),
    )
