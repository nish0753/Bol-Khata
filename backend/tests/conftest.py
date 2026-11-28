"""Shared test isolation: tests never depend on (or spend from) the real backend/.env."""

import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.setenv("REPLY_SCRIPT", "roman")
    monkeypatch.delenv("APP_LANGUAGE", raising=False)
    monkeypatch.setenv("CONFIDENCE_THRESHOLD", "0.7")
    monkeypatch.setenv("STT_PROVIDER", "gemini")
    monkeypatch.setenv("TTS_CACHE_DIR", str(tmp_path / "tts_cache"))
    monkeypatch.setenv("BOLKHATA_DB_PATH", str(tmp_path / "isolated.db"))
    # Never spend Sarvam credits from tests; test_tts.py sets a fake key with a mock transport.
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
