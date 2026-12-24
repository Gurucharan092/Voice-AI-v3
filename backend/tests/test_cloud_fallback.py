"""Cloud AI fails -> the same recording goes to the local pipeline, and nothing reaches the hospital unreviewed."""

import httpx
import pytest
from fastapi.testclient import TestClient

import app.asr as asr
import app.extract as extract
import app.main as main
from app import ai_status
from app.config import get_settings
from app.db import list_cases
from app.main import app
from app.services import asr_service
from tests.test_local_pipeline import confirm, run, send, tone  # noqa: F401

EMT = {"Authorization": "Bearer emt-test-token"}
client = TestClient(app)
CLOUD_JSON = '{"age": 57, "sex": "M", "mechanism_or_complaint": "chest pain", "vitals": {"hr": 106}}'


def provider(result):
    calls = []

    async def call(*args, **kwargs):
        calls.append(1)
        if isinstance(result, Exception):
            raise result
        return result

    call.calls = calls
    return call


@pytest.fixture
def cloud(monkeypatch):
    """cloud(speech=..., language=...): what Groq and Gemini answer. An exception means they fail."""
    monkeypatch.setattr(main, "local_pipeline_ready", lambda: True)

    def setup(speech, language):
        calls = [provider(speech), provider(speech), provider(language), provider(language)]
        monkeypatch.setattr(asr, "_call_groq_whisper", calls[0])
        monkeypatch.setattr(asr, "_call_gemini_audio", calls[1])
        monkeypatch.setattr(extract, "_call_groq_llama", calls[2])
        monkeypatch.setattr(extract, "_call_gemini_flash", calls[3])
        return calls

    return setup


def upload(**form):
    return client.post("/api/handover", headers=EMT, files={"audio": ("handover.wav", b"recording", "audio/wav")}, data=form)


HEARD = asr.ASRResult(transcript="57 year old man, chest pain, pulse 106", provider="groq-whisper", language="en")
FAILURES = {
    "wrong key": asr.ASRError("Groq HTTP 401: invalid api key"),
    "no key": asr.ASRError("GROQ_API_KEY is not configured"),
    "quota": asr.ASRError("Groq HTTP 429: rate limit"),
    "timeout": httpx.ReadTimeout("timed out"),
    "no internet": httpx.ConnectError("name resolution failed"),
}


def test_working_keys_are_not_affected(cloud):
    cloud(HEARD, CLOUD_JSON)
    r = upload()
    assert r.status_code == 200 and r.json()["case"]["asr_provider"] == "groq-whisper" and len(list_cases()) == 1


@pytest.mark.parametrize("failure", FAILURES.values(), ids=FAILURES.keys())
def test_failed_cloud_speech_asks_for_the_local_review(cloud, failure):
    cloud(failure, CLOUD_JSON)
    r = upload()
    assert r.status_code == 503 and r.json()["detail"].startswith("LOCAL_REVIEW_NEEDED")
    assert list_cases() == []


@pytest.mark.parametrize("failure", FAILURES.values(), ids=FAILURES.keys())
def test_failed_cloud_language_model_asks_for_the_local_review(cloud, failure):
    """Before, the rules parser made a case from this and it went straight to the hospital board."""
    cloud(HEARD, failure)
    r = upload()
    assert r.status_code == 503 and r.json()["detail"].startswith("LOCAL_REVIEW_NEEDED")
    assert list_cases() == []


def test_from_a_dead_key_to_the_hospital_board(cloud, run):  # noqa: F811
    cloud(FAILURES["wrong key"], CLOUD_JSON)
    assert upload().json()["detail"].startswith("LOCAL_REVIEW_NEEDED")
    draft = run()
    assert send(draft).status_code == 409 and list_cases() == []  # not before the paramedic confirms
    assert confirm(draft).status_code == 200 and list_cases() == []
    case_id = send(draft).json()["id"]
    assert [c.id for c in list_cases()] == [case_id]
    assert client.get(f"/api/cases/{case_id}", headers=EMT).status_code == 200  # the EMT screen can carry on with it


def test_the_browsers_own_transcript_does_not_skip_the_review(cloud):
    cloud(FAILURES["wrong key"], CLOUD_JSON)
    assert upload(transcript_hint="57 year old man pulse 106").status_code == 503 and list_cases() == []


def test_a_key_known_to_be_dead_is_not_tried_again(cloud, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_wrong")
    monkeypatch.setenv("GEMINI_API_KEY", "wrong")
    get_settings.cache_clear()
    calls = cloud(FAILURES["wrong key"], CLOUD_JSON)
    ai_status.record_failure("groq", status=401)
    ai_status.record_failure("gemini", status=401)
    assert upload().status_code == 503 and calls[0].calls == [] and calls[1].calls == []


def test_without_the_local_models_the_older_fallback_still_works(cloud, monkeypatch):
    cloud(FAILURES["wrong key"], FAILURES["wrong key"])
    monkeypatch.setattr(main, "local_pipeline_ready", lambda: False)
    assert upload().json()["detail"].startswith("DEVICE_TRANSCRIPT_NEEDED")
    r = upload(transcript_hint="57 year old man chest pain pulse 106")
    assert r.status_code == 200 and "rules" in r.json()["case"]["llm_provider"]


def test_words_without_audio_keep_the_older_path(cloud):
    cloud(FAILURES["wrong key"], FAILURES["wrong key"])
    r = client.post("/api/handover", headers=EMT, files={"audio": ("h.webm", asr.NO_AUDIO_MARKER, "audio/webm")},
                    data={"transcript_hint": "57 year old man chest pain pulse 106"})
    assert r.status_code == 200


def test_when_the_local_pipeline_is_ready(monkeypatch, tmp_path):
    monkeypatch.setattr(asr, "_import_faster_whisper", lambda: None)
    monkeypatch.setenv("LOCAL_PIPELINE_FALLBACK", "true")
    monkeypatch.setenv("LOCAL_WHISPER_MODEL", str(tmp_path))
    get_settings.cache_clear()
    assert asr_service.local_pipeline_ready() and client.get("/health").json()["local_pipeline"] is True
    monkeypatch.setenv("LOCAL_WHISPER_MODEL", "not-a-model")  # would need a download in the middle of an emergency
    get_settings.cache_clear()
    assert not asr_service.local_pipeline_ready()
    monkeypatch.setenv("LOCAL_WHISPER_MODEL", str(tmp_path))
    monkeypatch.setenv("ENABLE_LOCAL_ASR_FALLBACK", "true")
    get_settings.cache_clear()
    assert not asr_service.local_pipeline_ready()
