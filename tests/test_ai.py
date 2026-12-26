"""
Unit and API integration tests for VoiceFarm's Gemini Smart Listing Assistant.

Tests status reporting, input/MIME/size validation, Interactions API structured
output integration (mocked so no live API key or network call is required),
and graceful error handling.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import database as db
from backend.app.main import app
from backend.app.services import gemini_assistant as ga


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Create a FastAPI TestClient backed by an isolated temporary SQLite DB."""
    test_db = tmp_path / "ai_test.db"
    monkeypatch.setattr(db, "DB_PATH", test_db)
    with TestClient(app) as test_client:
        yield test_client


def test_mime_normalization_helpers() -> None:
    assert ga.normalize_audio_mime_type("audio/webm;codecs=opus") == "audio/webm"
    assert ga.normalize_audio_mime_type("audio/mp4") == "audio/m4a"
    assert ga.normalize_audio_mime_type("audio/x-wav") == "audio/wav"
    assert ga.normalize_audio_mime_type("application/pdf") is None

    assert ga.normalize_image_mime_type("image/jpg") == "image/jpeg"
    assert ga.normalize_image_mime_type("image/png; charset=binary") == "image/png"
    assert ga.normalize_image_mime_type("text/plain") is None


def test_ai_status_without_and_with_key(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res_off = client.get("/api/ai/status")
    assert res_off.status_code == 200
    assert res_off.json()["configured"] is False
    assert res_off.json()["sdk_installed"] is True
    assert res_off.json()["model"] == "gemini-4-hydrogen"

    health_off = client.get("/api/health").json()
    assert health_off["status"] == "ok"
    assert health_off["gemini_configured"] is False

    monkeypatch.setenv("GEMINI_API_KEY", "test-placeholder-key")
    res_on = client.get("/api/ai/status")
    assert res_on.status_code == 200
    assert res_on.json()["configured"] is True


def test_parse_listing_returns_503_when_unconfigured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = client.post(
        "/api/ai/parse-listing",
        data={"text": "2 quintals tomato 20 rupees", "ui_language": "en"},
    )
    assert response.status_code == 503


def test_parse_listing_validation_errors(client: TestClient) -> None:
    # Missing all inputs (no text, audio, or image)
    empty_res = client.post("/api/ai/parse-listing", data={"ui_language": "en"})
    assert empty_res.status_code == 422

    # Unsupported audio MIME type
    bad_audio = client.post(
        "/api/ai/parse-listing",
        data={"ui_language": "en"},
        files={"audio": ("doc.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert bad_audio.status_code == 415

    # Unsupported image MIME type
    bad_image = client.post(
        "/api/ai/parse-listing",
        data={"ui_language": "en"},
        files={"image": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_image.status_code == 415

    # Oversized media (> 8 MB)
    huge_payload = b"x" * (8 * 1024 * 1024 + 10)
    too_big = client.post(
        "/api/ai/parse-listing",
        data={"ui_language": "en"},
        files={"audio": ("big.wav", huge_payload, "audio/wav")},
    )
    assert too_big.status_code == 413


def test_parse_listing_multimodal_interactions_api(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured_calls: list[dict] = []

    class FakeAsyncInteractions:
        async def create(self, **kwargs):
            captured_calls.append(kwargs)
            payload = {
                "crop_name": "टमाटर",
                "quantity_kg": 200.0,
                "price_inr_per_kg": 25.0,
                "seller_label": None,
                "location_label": "Nashik",
                "detected_language": "hi",
                "transcript": "नासिक से 2 क्विंटल टमाटर 25 रुपये किलो",
                "assistant_note": "2 क्विंटल को 200 किलोग्राम में बदला गया और फ़ॉर्म भरा गया।",
            }
            return SimpleNamespace(output_text=json.dumps(payload, ensure_ascii=False))

    fake_client = SimpleNamespace(aio=SimpleNamespace(interactions=FakeAsyncInteractions()))

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-12345")
    monkeypatch.setattr(ga, "_create_genai_client", lambda api_key: fake_client)

    response = client.post(
        "/api/ai/parse-listing",
        data={"text": "2 quintal tamatar Nashik se 25 rupay kilo", "ui_language": "hi"},
        files={
            "audio": ("voice.webm", b"fake-audio-bytes", "audio/webm;codecs=opus"),
            "image": ("tomato.jpg", b"fake-image-bytes", "image/jpeg"),
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["crop_name"] == "टमाटर"
    assert body["quantity_kg"] == 200.0
    assert body["price_inr_per_kg"] == 25.0
    assert body["location_label"] == "Nashik"
    assert body["detected_language"] == "hi"
    assert body["source"] == "gemini"
    assert body["model"] == "gemini-4-hydrogen"

    assert len(captured_calls) == 1
    call = captured_calls[0]
    assert call["model"] == "gemini-4-hydrogen"
    assert call["store"] is False
    assert call["response_format"]["type"] == "text"
    assert call["response_format"]["mime_type"] == "application/json"
    assert "schema" in call["response_format"]

    block_types = [block["type"] for block in call["input"]]
    assert block_types == ["text", "audio", "image"]
    assert call["input"][1]["mime_type"] == "audio/webm"
    assert call["input"][2]["mime_type"] == "image/jpeg"


def test_parse_listing_handles_gemini_failure_gracefully(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FailingAsyncInteractions:
        async def create(self, **_kwargs):
            raise RuntimeError("Upstream timeout with secret test-key-999")

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(interactions=FailingAsyncInteractions())
    )

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-999")
    monkeypatch.setattr(ga, "_create_genai_client", lambda api_key: fake_client)

    response = client.post(
        "/api/ai/parse-listing",
        data={"text": "50 kg onion", "ui_language": "en"},
    )
    assert response.status_code == 502
    assert "test-key-999" not in response.text
