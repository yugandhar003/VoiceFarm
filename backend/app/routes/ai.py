"""
VoiceFarm — Gemini AI Assistant API Routes

Exposes `/api/ai/status` and `/api/ai/parse-listing` so the mobile-first
frontend can parse natural multilingual speech/text, recorded audio clips,
and optional crop photos via Gemini Interactions API.
"""

from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from backend.app.schemas import (
    AIParseListingResponse,
    GeminiStatusResponse,
    SupportedLanguage,
)
from backend.app.services.gemini_assistant import (
    GeminiNotConfiguredError,
    GeminiServiceError,
    extract_listing_with_gemini,
    get_gemini_status,
    normalize_audio_mime_type,
    normalize_image_mime_type,
)

router = APIRouter(prefix="/api/ai", tags=["AI Assistant"])

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB per uploaded media file


@router.get("/status", response_model=GeminiStatusResponse)
def ai_status() -> GeminiStatusResponse:
    """Return whether Gemini Smart Listing Assistant is configured."""
    return get_gemini_status()


async def _read_validated_upload(
    upload: Optional[UploadFile],
    normalizer,
    label: str,
) -> tuple[Optional[bytes], Optional[str]]:
    """Read an optional UploadFile, enforcing size and MIME allow-lists."""
    if upload is None:
        return None, None

    raw_bytes = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_bytes) == 0:
        return None, None
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"{label} file exceeds maximum size of 8 MB.",
        )

    normalized_mime = normalizer(upload.content_type)
    if not normalized_mime:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported {label.lower()} format: {upload.content_type or 'unknown'}.",
        )

    return raw_bytes, normalized_mime


@router.post("/parse-listing", response_model=AIParseListingResponse)
async def parse_listing_with_ai(
    text: Optional[str] = Form(default=None, max_length=1000),
    ui_language: SupportedLanguage = Form(default="en"),
    audio: Optional[UploadFile] = File(default=None),
    image: Optional[UploadFile] = File(default=None),
) -> AIParseListingResponse:
    """
    Extract structured crop listing fields from natural text, recorded audio,
    and/or a crop image using the Gemini Interactions API.
    """
    cleaned_text = text.strip() if text and text.strip() else None
    audio_bytes, audio_mime = await _read_validated_upload(
        audio, normalize_audio_mime_type, "Audio"
    )
    image_bytes, image_mime = await _read_validated_upload(
        image, normalize_image_mime_type, "Image"
    )

    if not cleaned_text and not audio_bytes and not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide spoken/typed text, an audio recording, or a crop photo.",
        )

    try:
        return await extract_listing_with_gemini(
            text=cleaned_text,
            ui_language=ui_language,
            audio_bytes=audio_bytes,
            audio_mime_type=audio_mime,
            image_bytes=image_bytes,
            image_mime_type=image_mime,
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GeminiServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
