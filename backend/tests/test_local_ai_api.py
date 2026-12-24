"""The separate endpoints for each local AI service, with stand-ins for the models."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

import app.local_ai_api as api
from app.main import app
from app.services.llm_service import LLMService
from app.services.tts_service import TTSService
from tests.test_service_asr import fake_service, tone  # noqa: F401
from tests.test_service_llm import EMPTY
from tests.test_service_tts import FakeVoice

EMT = {"Authorization": "Bearer emt-test-token"}
client = TestClient(app)


def ollama(handler):
    return lambda: LLMService(transport=httpx.MockTransport(handler))


def test_transcribe(tone, monkeypatch):  # noqa: F811
    monkeypatch.setattr(api, "get_asr_service", fake_service)
    r = client.post("/api/asr/transcribe", headers=EMT, files={"audio": ("a.wav", tone.read_bytes())}, data={"language": "en"})
    assert r.status_code == 200 and r.json()["text"] == "BP 146 by 84" and r.json()["file_name"] == "a.wav"


@pytest.mark.parametrize("name, data", [("a.wav", b""), ("a.wav", b"not audio" * 99), ("a.txt", b"hello")])
def test_bad_audio_is_422(name, data, monkeypatch):
    monkeypatch.setattr(api, "get_asr_service", fake_service)
    assert client.post("/api/asr/transcribe", headers=EMT, files={"audio": (name, data)}).status_code == 422


def test_too_large_and_wrong_language(tone, monkeypatch):  # noqa: F811
    monkeypatch.setattr(api, "get_asr_service", fake_service)
    big = {"audio": ("a.wav", b"0" * (10 * 1024 * 1024 + 1))}
    assert client.post("/api/asr/transcribe", headers=EMT, files=big).status_code == 413
    r = client.post("/api/asr/transcribe", headers=EMT, files={"audio": ("a.wav", tone.read_bytes())}, data={"language": "fr"})
    assert r.status_code == 422


def test_extract(monkeypatch):
    answer = {"message": {"content": json.dumps({**EMPTY, "pulse": 92, "spo2": 99})}}
    monkeypatch.setattr(api, "get_llm_service", ollama(lambda _: httpx.Response(200, json=answer)))
    body = client.post("/api/llm/extract", headers=EMT, json={"transcript": "pulse 92"}).json()
    assert body["data"]["vitals"]["pulse"] == 92
    assert body["data"]["vitals"]["spo2"] is None and "vitals.spo2" in body["needs_review"]


def test_extract_errors(monkeypatch):
    def refuse(_):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(api, "get_llm_service", ollama(refuse))
    assert client.post("/api/llm/extract", headers=EMT, json={"transcript": "pulse 92"}).status_code == 503
    monkeypatch.setattr(api, "get_llm_service", ollama(lambda _: httpx.Response(200, json={"message": {"content": "{"}})))
    assert client.post("/api/llm/extract", headers=EMT, json={"transcript": "pulse 92"}).status_code == 502
    for bad in ("", "   "):
        assert client.post("/api/llm/extract", headers=EMT, json={"transcript": bad}).status_code == 422


def test_speech(tmp_path, monkeypatch):
    s = TTSService(voice_dir=str(tmp_path), output_dir=str(tmp_path), voices={"en": "v", "hi": ""})
    s._loaded["v"] = FakeVoice()
    monkeypatch.setattr(api, "get_tts_service", lambda: s)
    r = client.post("/api/tts/generate", headers=EMT, json={"text": "Recorded."})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"
    assert client.post("/api/tts/generate", headers=EMT, json={"text": "मरीज़", "language": "hi"}).status_code == 422
    s._loaded.clear()
    assert client.post("/api/tts/generate", headers=EMT, json={"text": "Recorded."}).status_code == 503


def test_health_is_open_and_never_fails(monkeypatch):
    def refuse(_):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(api, "get_llm_service", ollama(refuse))
    body = client.get("/api/health").json()
    assert body["backend"] is True and body["llm"]["available"] is False and body["status"] == "degraded"


def test_sign_in_is_required():
    assert client.post("/api/llm/extract", json={"transcript": "pulse 92"}).status_code == 401
    er = {"Authorization": "Bearer er-test-token"}
    assert client.post("/api/llm/extract", headers=er, json={"transcript": "pulse 92"}).status_code == 403
