"""Text-to-speech via Sarvam Bulbul, with a disk cache and a character budget.

Credits are limited, so:
- each unique (model, speaker, pace, text) is synthesized once and cached on disk;
- billed characters are counted, and calls stop at SARVAM_CHAR_BUDGET;
- any failure raises TTSUnavailable and the browser falls back to its own voice.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
from pathlib import Path

import httpx

SARVAM_URL = "https://api.sarvam.ai/text-to-speech"
CACHE_DIR = Path(__file__).parent / "tts_cache"
MAX_TEXT_CHARS = 300
_lock = threading.Lock()


class TTSUnavailable(RuntimeError):
    """No key, budget used up, text too long, or the Sarvam call failed."""


def _settings(language_code: str = "hi-IN") -> dict[str, str | float | int]:
    if language_code == "en-IN":
        speaker = os.getenv("SARVAM_SPEAKER_EN", "simran_en_customer")
    else:
        speaker = os.getenv("SARVAM_SPEAKER", "ritu_hi_customer")
    return {
        "language_code": language_code,
        "model": os.getenv("SARVAM_MODEL", "bulbul:v4-flash"),
        "speaker": speaker,
        "pace": float(os.getenv("SARVAM_PACE", "1.0")),
        "budget": int(os.getenv("SARVAM_CHAR_BUDGET", "30000")),
    }


def cache_dir() -> Path:
    return Path(os.getenv("TTS_CACHE_DIR") or CACHE_DIR)


def _usage_file() -> Path:
    return cache_dir() / "usage.json"


def chars_used() -> int:
    try:
        return int(json.loads(_usage_file().read_text())["chars"])
    except (FileNotFoundError, KeyError, ValueError):
        return 0


def _add_usage(chars: int) -> None:
    path = _usage_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"chars": chars_used() + chars}))


def _cache_key(text: str, settings: dict) -> str:
    raw = json.dumps(
        [settings["language_code"], settings["model"], settings["speaker"], settings["pace"], text],
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def synthesize(text: str, *, language_code: str = "hi-IN", client: httpx.Client | None = None) -> bytes:
    """Return MP3 bytes for the text, from cache when possible."""
    text = " ".join(text.split())
    if not text:
        raise TTSUnavailable("Empty text")
    if len(text) > MAX_TEXT_CHARS:
        raise TTSUnavailable(f"Text longer than {MAX_TEXT_CHARS} characters")

    settings = _settings(language_code)
    path = cache_dir() / f"{_cache_key(text, settings)}.mp3"
    if path.exists():
        return path.read_bytes()

    api_key = os.getenv("SARVAM_API_KEY")
    if not api_key:
        raise TTSUnavailable("SARVAM_API_KEY is empty")

    with _lock:  # keep the budget check and the usage update together
        if path.exists():
            return path.read_bytes()
        if chars_used() + len(text) > int(settings["budget"]):
            raise TTSUnavailable("Sarvam character budget used up (SARVAM_CHAR_BUDGET)")
        owned = client is None
        http = client or httpx.Client(timeout=15)
        try:
            response = http.post(
                SARVAM_URL,
                headers={"api-subscription-key": api_key},
                json={
                    "text": text,
                    "language_code": settings["language_code"],
                    "model": settings["model"],
                    "speaker": settings["speaker"],
                    "pace": settings["pace"],
                    "speech_sample_rate": 22050,
                    "output_audio_codec": "mp3",
                },
            )
        except httpx.HTTPError as exc:
            raise TTSUnavailable(f"Sarvam request failed: {exc}") from exc
        finally:
            if owned:
                http.close()
        if response.status_code != 200:
            raise TTSUnavailable(f"Sarvam returned {response.status_code}: {response.text[:300]}")
        try:
            audio = b"".join(base64.b64decode(chunk) for chunk in response.json()["audios"])
        except (KeyError, ValueError, TypeError) as exc:
            raise TTSUnavailable("Unexpected Sarvam response") from exc
        if not audio:
            raise TTSUnavailable("Sarvam returned no audio")

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
        _add_usage(len(text))
        return audio
