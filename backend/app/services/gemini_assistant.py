"""
VoiceFarm — Gemini Smart Listing Assistant Service

Uses the official `google-genai` SDK and the Interactions API
(`client.aio.interactions.create`) with Structured Outputs to turn
natural multilingual speech/text and optional crop photos (English,
Hindi, Telugu, or code-mixed) into validated crop listing fields.
"""

import base64
import logging
import os
from typing import Any, Optional

from pydantic import ValidationError

from backend.app.schemas import (
    AIParseListingResponse,
    GeminiStatusResponse,
    ParsedListingExtraction,
    SupportedLanguage,
)

try:
    from google import genai
except ImportError:  # pragma: no cover - handled gracefully when SDK is absent
    genai = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"

UI_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "te": "Telugu",
}

SUPPORTED_AUDIO_MIME_TYPES = frozenset(
    {
        "audio/wav",
        "audio/mp3",
        "audio/mpeg",
        "audio/ogg",
        "audio/webm",
        "audio/m4a",
        "audio/aac",
        "audio/flac",
        "audio/opus",
    }
)

SUPPORTED_IMAGE_MIME_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/heic",
        "image/heif",
        "image/gif",
    }
)

AUDIO_MIME_ALIASES: dict[str, str] = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/mp4": "audio/m4a",
    "audio/x-m4a": "audio/m4a",
    "video/webm": "audio/webm",
}

IMAGE_MIME_ALIASES: dict[str, str] = {
    "image/jpg": "image/jpeg",
}

SYSTEM_INSTRUCTION = (
    "You are VoiceFarm's multilingual agricultural marketplace assistant for Indian farmers. "
    "Extract structured crop listing fields from spoken audio, text, and/or crop photos in "
    "English, Hindi, Telugu, or code-mixed speech (such as Hinglish or Tenglish). "
    "Rules:\n"
    "1. Convert Indian agricultural quantity units accurately to kilograms: "
    "1 quintal = 100 kg, 1 ton/tonne = 1000 kg, 1000 grams = 1 kg.\n"
    "2. Express price strictly in INR per kilogram (e.g., if ₹2000 per quintal, divide by 100 to get 20). "
    "If total lot price and quantity are both given (e.g., 50 kg for ₹1000), compute per-kg price (20).\n"
    "3. Never invent values that are neither stated nor clearly visible in the photo. Leave unknown fields null.\n"
    "4. If a crop photo is provided without a spoken/typed crop name, identify the crop from the image.\n"
    "5. Keep assistant_note to one helpful sentence in the requested UI language."
)


class GeminiNotConfiguredError(RuntimeError):
    """Raised when the Gemini SDK or GEMINI_API_KEY is not configured."""


class GeminiServiceError(RuntimeError):
    """Raised when a Gemini API call fails or returns invalid structured output."""


def get_configured_model() -> str:
    """Return the configured Gemini model identifier."""
    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
    return model or DEFAULT_GEMINI_MODEL


def get_gemini_status() -> GeminiStatusResponse:
    """Report whether the Gemini SDK and API key are available without exposing secrets."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    sdk_installed = genai is not None
    return GeminiStatusResponse(
        configured=bool(sdk_installed and api_key and api_key != "your_gemini_api_key_here"),
        sdk_installed=sdk_installed,
        model=get_configured_model(),
    )


def normalize_audio_mime_type(mime_type: Optional[str]) -> Optional[str]:
    """Strip codec parameters (e.g. `;codecs=opus`) and normalize supported audio MIME types."""
    if not mime_type:
        return None
    base = mime_type.split(";", 1)[0].strip().lower()
    normalized = AUDIO_MIME_ALIASES.get(base, base)
    return normalized if normalized in SUPPORTED_AUDIO_MIME_TYPES else None


def normalize_image_mime_type(mime_type: Optional[str]) -> Optional[str]:
    """Normalize supported image MIME types."""
    if not mime_type:
        return None
    base = mime_type.split(";", 1)[0].strip().lower()
    normalized = IMAGE_MIME_ALIASES.get(base, base)
    return normalized if normalized in SUPPORTED_IMAGE_MIME_TYPES else None


def _clean_text(value: Optional[str], max_length: int = 80) -> Optional[str]:
    if not value:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    return cleaned[:max_length]


def _sanitize_extraction(
    raw: ParsedListingExtraction,
    fallback_text: Optional[str],
) -> ParsedListingExtraction:
    """Validate and clamp extracted values to match ListingCreate constraints."""
    qty = round(raw.quantity_kg, 2) if raw.quantity_kg is not None and raw.quantity_kg > 0 else None
    price = (
        round(raw.price_inr_per_kg, 2)
        if raw.price_inr_per_kg is not None and raw.price_inr_per_kg >= 0
        else None
    )
    transcript = _clean_text(raw.transcript, max_length=500) or _clean_text(
        fallback_text, max_length=500
    )

    return ParsedListingExtraction(
        crop_name=_clean_text(raw.crop_name),
        quantity_kg=qty,
        price_inr_per_kg=price,
        seller_label=_clean_text(raw.seller_label),
        location_label=_clean_text(raw.location_label),
        detected_language=raw.detected_language,
        transcript=transcript,
        assistant_note=_clean_text(raw.assistant_note, max_length=240)
        or "Extracted listing details with Gemini AI.",
    )


def build_extraction_contents(
    *,
    text: Optional[str],
    ui_language: SupportedLanguage,
    audio_bytes: Optional[bytes] = None,
    audio_mime_type: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    image_mime_type: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Build multimodal Interactions API content blocks from text, audio, and image inputs."""
    language_name = UI_LANGUAGE_NAMES.get(ui_language, "English")
    prompt_parts = [
        f"Extract crop listing fields from the provided input. Write assistant_note in {language_name}."
    ]
    if text and text.strip():
        prompt_parts.append(f"Farmer text/transcript: {text.strip()}")
    if audio_bytes:
        prompt_parts.append("An audio recording of the farmer is attached. Transcribe it in `transcript`.")
    if image_bytes:
        prompt_parts.append(
            "A crop photo is attached. Identify the crop if missing and note visible produce details."
        )

    content_blocks: list[dict[str, Any]] = [
        {"type": "text", "text": "\n".join(prompt_parts)}
    ]

    if audio_bytes and audio_mime_type:
        content_blocks.append(
            {
                "type": "audio",
                "data": base64.b64encode(audio_bytes).decode("utf-8"),
                "mime_type": audio_mime_type,
            }
        )

    if image_bytes and image_mime_type:
        content_blocks.append(
            {
                "type": "image",
                "data": base64.b64encode(image_bytes).decode("utf-8"),
                "mime_type": image_mime_type,
            }
        )

    return content_blocks


def _create_genai_client(api_key: str) -> Any:
    if genai is None:
        raise GeminiNotConfiguredError("google-genai package is not installed.")
    return genai.Client(api_key=api_key)


async def extract_listing_with_gemini(
    *,
    text: Optional[str] = None,
    ui_language: SupportedLanguage = "en",
    audio_bytes: Optional[bytes] = None,
    audio_mime_type: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    image_mime_type: Optional[str] = None,
) -> AIParseListingResponse:
    """
    Call Gemini Interactions API with structured JSON output to extract listing fields.
    """
    status_info = get_gemini_status()
    if not status_info.sdk_installed:
        raise GeminiNotConfiguredError("google-genai SDK is not installed.")
    if not status_info.configured:
        raise GeminiNotConfiguredError(
            "GEMINI_API_KEY is not configured. Copy .env.example to .env and add your key."
        )

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = status_info.model
    content_blocks = build_extraction_contents(
        text=text,
        ui_language=ui_language,
        audio_bytes=audio_bytes,
        audio_mime_type=audio_mime_type,
        image_bytes=image_bytes,
        image_mime_type=image_mime_type,
    )

    try:
        client = _create_genai_client(api_key)
        interaction = await client.aio.interactions.create(
            model=model,
            system_instruction=SYSTEM_INSTRUCTION,
            input=content_blocks,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": ParsedListingExtraction.model_json_schema(),
            },
            store=False,
        )
    except GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.warning("Gemini interaction failed: %s", type(exc).__name__)
        raise GeminiServiceError("Gemini API request failed.") from exc

    output_text = getattr(interaction, "output_text", None)
    if not output_text:
        raise GeminiServiceError("Gemini returned an empty response.")

    try:
        parsed = ParsedListingExtraction.model_validate_json(output_text)
    except ValidationError as exc:
        logger.warning("Gemini structured output validation failed: %s", exc)
        raise GeminiServiceError("Gemini response did not match expected schema.") from exc

    sanitized = _sanitize_extraction(parsed, fallback_text=text)
    return AIParseListingResponse(**sanitized.model_dump(), model=model)
