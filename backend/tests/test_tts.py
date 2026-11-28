"""TTS tests: Sarvam is mocked with httpx.MockTransport, so no credits are spent."""

import base64
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import main
import tts


@pytest.fixture(autouse=True)
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TTS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setenv("SARVAM_CHAR_BUDGET", "1000")
    monkeypatch.setenv("SARVAM_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_SPEAKER", "ritu_hi_customer")


class FakeSarvam:
    def __init__(self, status: int = 200, body: dict | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.status = status
        self.body = body if body is not None else {"request_id": "r1", "audios": [base64.b64encode(b"MP3DATA").decode()]}

    def client(self) -> httpx.Client:
        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body)

        return httpx.Client(transport=httpx.MockTransport(handler))


def test_synthesize_sends_documented_request() -> None:
    fake = FakeSarvam()
    audio = tts.synthesize("रमेश चाचा के खाते में ₹150 उधार लिख दिया।", client=fake.client())
    assert audio == b"MP3DATA"
    [request] = fake.requests
    assert str(request.url) == tts.SARVAM_URL
    assert request.headers["api-subscription-key"] == "test-key"
    body = json.loads(request.content)
    assert body["language_code"] == "hi-IN"
    assert body["model"] == "bulbul:v4-flash"
    assert body["speaker"] == "ritu_hi_customer"
    assert body["output_audio_codec"] == "mp3"


def test_cache_means_each_sentence_is_billed_once() -> None:
    fake = FakeSarvam()
    tts.synthesize("नमस्ते", client=fake.client())
    tts.synthesize("नमस्ते", client=fake.client())
    tts.synthesize("  नमस्ते  ", client=fake.client())  # whitespace-normalized
    assert len(fake.requests) == 1
    assert tts.chars_used() == len("नमस्ते")


def test_cached_audio_served_even_without_key(monkeypatch) -> None:
    tts.synthesize("नमस्ते", client=FakeSarvam().client())
    monkeypatch.delenv("SARVAM_API_KEY")
    assert tts.synthesize("नमस्ते") == b"MP3DATA"


def test_budget_stops_calls(monkeypatch) -> None:
    monkeypatch.setenv("SARVAM_CHAR_BUDGET", "10")
    fake = FakeSarvam()
    tts.synthesize("12345", client=fake.client())
    with pytest.raises(tts.TTSUnavailable, match="budget"):
        tts.synthesize("abcdefgh", client=fake.client())
    assert len(fake.requests) == 1


def test_missing_key_raises(monkeypatch) -> None:
    monkeypatch.delenv("SARVAM_API_KEY")
    with pytest.raises(tts.TTSUnavailable):
        tts.synthesize("नमस्ते")


def test_too_long_text_never_calls_sarvam() -> None:
    fake = FakeSarvam()
    with pytest.raises(tts.TTSUnavailable):
        tts.synthesize("a" * (tts.MAX_TEXT_CHARS + 1), client=fake.client())
    assert fake.requests == []


@pytest.mark.parametrize("status, body", [(429, {"error": {"message": "rate"}}), (200, {"audios": []}), (200, {"x": 1})])
def test_sarvam_errors_raise_and_are_not_billed(status, body) -> None:
    with pytest.raises(tts.TTSUnavailable):
        tts.synthesize("नमस्ते", client=FakeSarvam(status, body).client())
    assert tts.chars_used() == 0


def test_endpoint_returns_mp3(monkeypatch) -> None:
    monkeypatch.setattr(tts, "synthesize", lambda text, language_code: b"MP3DATA")
    with TestClient(main.app) as client:
        response = client.post("/api/tts", json={"text": "नमस्ते"})
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"MP3DATA"


def test_endpoint_503_when_unavailable(monkeypatch) -> None:
    monkeypatch.delenv("SARVAM_API_KEY")
    with TestClient(main.app) as client:
        response = client.post("/api/tts", json={"text": "नमस्ते"})
    assert response.status_code == 503


def test_endpoint_rejects_long_text() -> None:
    response = TestClient(main.app).post("/api/tts", json={"text": "a" * 301})
    assert response.status_code == 422


def test_usage_endpoint() -> None:
    tts.synthesize("नमस्ते", client=FakeSarvam().client())
    body = TestClient(main.app).get("/api/tts/usage").json()
    assert body == {"chars_used": len("नमस्ते"), "budget": 1000}


def test_english_uses_en_in_and_english_speaker(monkeypatch) -> None:
    monkeypatch.setenv("SARVAM_SPEAKER_EN", "simran_en_customer")
    fake = FakeSarvam()
    tts.synthesize("Hello", language_code="en-IN", client=fake.client())
    body = json.loads(fake.requests[0].content)
    assert body["language_code"] == "en-IN" and body["speaker"] == "simran_en_customer"


def test_same_text_different_language_cached_separately() -> None:
    fake = FakeSarvam()
    tts.synthesize("OK", language_code="hi-IN", client=fake.client())
    tts.synthesize("OK", language_code="en-IN", client=fake.client())
    assert len(fake.requests) == 2
