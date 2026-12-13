"""On-device fallback when the AI keys do not work: key health, rules parser, device transcript,
2G packet with checksum, and the later sync (reconcile) under the case id the phone made."""

from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app import ai_status, asr, extract
from app.config import get_settings
from app.main import app
from app.schema import ATMIST, Vitals
from app.sms import encode_sms_packet

EMT = {"Authorization": "Bearer emt-test-token"}
ER = {"Authorization": "Bearer er-test-token"}


@pytest.fixture(autouse=True)
def _fresh_status(monkeypatch):
    monkeypatch.setenv("MOCK_AI_FALLBACK", "false")
    monkeypatch.setenv("ENABLE_LOCAL_ASR_FALLBACK", "false")
    get_settings.cache_clear()
    ai_status.reset()
    # No real network calls from the startup key check
    monkeypatch.setattr(ai_status, "probe_keys", _no_probe)
    yield
    ai_status.reset()


async def _no_probe(force: bool = False):
    return ai_status.snapshot()


def _dead_keys(monkeypatch):
    """Keys are set but revoked (Groq 401) and out of quota (Gemini 429)."""
    monkeypatch.setenv("GROQ_API_KEY", "gsk_revoked_key")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_spent_key")
    get_settings.cache_clear()

    async def groq_llm(*_a, **_k):
        raise extract.ExtractionError('Groq Llama HTTP 401: {"error":"invalid_api_key"}')

    async def gemini_llm(*_a, **_k):
        raise extract.ExtractionError("Gemini Flash HTTP 429: RESOURCE_EXHAUSTED quota")

    async def groq_asr(*_a, **_k):
        raise asr.ASRError("Groq Whisper HTTP 401: invalid_api_key")

    async def gemini_asr(*_a, **_k):
        raise asr.ASRError("Gemini Audio HTTP 429: quota")

    monkeypatch.setattr(extract, "_call_groq_llama", groq_llm)
    monkeypatch.setattr(extract, "_call_gemini_flash", gemini_llm)
    monkeypatch.setattr(asr, "_call_groq_whisper", groq_asr)
    monkeypatch.setattr(asr, "_call_gemini_audio", gemini_asr)


def test_classify_explains_why_a_key_failed():
    assert ai_status.classify(message="Groq Llama HTTP 401: invalid") == "invalid_key"
    assert ai_status.classify(status=403) == "invalid_key"
    assert ai_status.classify(message="Gemini Flash HTTP 429: quota") == "quota"
    assert ai_status.classify(exc=httpx.ConnectTimeout("x")) == "unreachable"
    assert ai_status.classify(message="GROQ_API_KEY is not configured") == "missing"
    assert ai_status.classify(status=503) == "provider_error"


@pytest.mark.asyncio
async def test_dead_keys_fall_back_to_the_rules_parser(monkeypatch):
    _dead_keys(monkeypatch)
    out = await extract.extract_atmist("58 year old male chest pain BP 90 by 60 pulse 118 SpO2 94 ETA 7 minutes")
    assert out.provider == "rules-fallback (AI keys failed)"
    assert (out.atmist.vitals.sbp, out.atmist.vitals.dbp, out.atmist.vitals.hr) == (90, 60, 118)
    snap = ai_status.snapshot()
    assert snap["groq"]["state"] == "invalid_key"
    assert snap["gemini"]["state"] == "quota"
    assert snap["cloud_ok"] is False and snap["mode"] == "fallback"


@pytest.mark.asyncio
async def test_rules_fallback_can_be_switched_off(monkeypatch):
    _dead_keys(monkeypatch)
    monkeypatch.setenv("KEYLESS_FALLBACK", "false")
    get_settings.cache_clear()
    with pytest.raises(extract.ExtractionError):
        await extract.extract_atmist("pulse 118")


def test_health_reports_fallback_mode_and_handover_still_works(monkeypatch):
    _dead_keys(monkeypatch)
    with TestClient(app) as client:
        # Audio with no device transcript: the phone is told to recognise speech itself
        no_hint = client.post("/api/handover", files={"audio": ("h.webm", b"\x1a\x45\xdf\xa3fake", "audio/webm")},
                              headers=EMT)
        assert no_hint.status_code == 503
        assert no_hint.json()["detail"].startswith("DEVICE_TRANSCRIPT_NEEDED")

        health = client.get("/health").json()
        assert health["keyless_fallback"] is True
        assert health["ai"]["mode"] == "fallback"
        assert health["ai"]["groq"]["state"] == "invalid_key"

        # Same audio with the phone's own transcript: the handover goes through on the rules parser
        ok = client.post(
            "/api/handover",
            files={"audio": ("h.webm", b"\x1a\x45\xdf\xa3fake", "audio/webm")},
            data={"transcript_hint": "48 year old male chest pain BP 90 by 60 pulse 118 SpO2 94"},
            headers=EMT,
        )
        assert ok.status_code == 200, ok.text
        case = ok.json()["case"]
        assert case["asr_provider"] == "browser-speech-recognition"
        assert case["llm_provider"] == "rules-fallback (AI keys failed)"
        assert case["atmist"]["vitals"]["hr"] == 118
        assert case["readback"] is not None  # the paramedic still confirms every number

        assert client.get("/api/ai-status", headers=ER).json()["mode"] == "fallback"


def test_success_clears_the_failure():
    ai_status.record_failure("groq", message="Groq Whisper HTTP 401")
    ai_status.record_success("groq")
    with patch.object(ai_status, "_key_for", return_value="gsk_real"):
        assert ai_status.snapshot()["groq"]["state"] == "ok"


def _packet(case_id: str, **vitals) -> str:
    atmist = ATMIST(age=48, sex="M", mechanism_or_complaint="chest pain",
                    vitals=Vitals(**({"sbp": 90, "dbp": 60, "hr": 118} | vitals)), eta_min=7)
    return encode_sms_packet(atmist, esi_level=1, case_id=case_id)


def test_reconcile_packet_then_full_transcript_never_overwrites_confirmed_numbers(monkeypatch):
    monkeypatch.setenv("MOCK_AI_FALLBACK", "true")
    get_settings.cache_clear()
    with TestClient(app) as client:
        packet = _packet("GH-0FF11E")
        # Rung 2: the 2G-size packet over a weak data link creates the case under the phone's id
        first = client.post("/api/cases/GH-0FF11E/reconcile", json={"packet": packet, "vitals_confirmed": True},
                            headers=EMT)
        assert first.status_code == 200, first.text
        case = first.json()["case"]
        assert case["id"] == "GH-0FF11E" and case["via_sms"] is True
        assert case["vitals_confirmed"] is True
        n_timeline = len(case["timeline"])

        # The SMS of the same packet arrives later through the gateway: not applied twice
        again = client.post("/api/cases/GH-0FF11E/reconcile", json={"packet": packet}, headers=EMT).json()["case"]
        assert len(again["timeline"]) == n_timeline

        # Data is back: the whole handover fills what the packet could not carry
        full = client.post(
            "/api/cases/GH-0FF11E/reconcile",
            json={"packet": packet, "transcript": "48 male chest pain BP 95 by 60 pulse 120 RR 28 allergic to penicillin"},
            headers=EMT,
        ).json()["case"]
        v = full["atmist"]["vitals"]
        assert (v["sbp"], v["dbp"], v["hr"]) == (90, 60, 118)  # confirmed on the phone: unchanged
        assert v["rr"] == 28  # new detail filled in
        assert full["atmist"]["allergies"] == ["penicillin"]
        assert full["transcript"].startswith("48 male chest pain")
        assert full["vitals_confirmed"] is False  # RR 28 was never read back: confirm it
        assert full["readback"]["items"][0]["field"] == "rr"
        assert full["timeline"][-1]["changed_fields"]["reconciled"] is True
        assert len(client.get("/api/cases", headers=ER).json()) == 1


def test_reconcile_rejects_mismatched_or_unknown_cases():
    with TestClient(app) as client:
        assert client.post("/api/cases/GH-0FF11E/reconcile", json={"packet": _packet("GH-ABCD12")},
                           headers=EMT).status_code == 400
        assert client.post("/api/cases/GH-0FF11E/reconcile", json={"transcript": "pulse 90"},
                           headers=EMT).status_code == 404
        assert client.post("/api/cases/not-an-id/reconcile", json={"transcript": "pulse 90"},
                           headers=EMT).status_code == 400
        assert client.post("/api/cases/GH-0FF11E/reconcile", json={"packet": _packet("GH-0FF11E")},
                           headers=ER).status_code == 403
        corrupted = _packet("GH-0FF11E").replace("HR118", "HR18")
        assert client.post("/api/cases/GH-0FF11E/reconcile", json={"packet": corrupted},
                           headers=EMT).status_code == 400


def test_full_sync_keeps_values_the_phone_read_back_as_confirmed(monkeypatch):
    """Sugar is not in the 2G packet; the phone's full record carries it and it stays confirmed."""
    monkeypatch.setenv("MOCK_AI_FALLBACK", "true")
    get_settings.cache_clear()
    phone = ATMIST(age=62, sex="F", mechanism_or_complaint="seizure", eta_min=12,
                   vitals=Vitals(sbp=150, dbp=90, hr=124, spo2=91, avpu="V", glucose_mgdl=54))
    packet = encode_sms_packet(phone, esi_level=2, case_id="GH-5EED01")
    with TestClient(app) as client:
        body = {"packet": packet, "atmist": phone.model_dump(), "vitals_confirmed": True,
                "transcript": "62 female seizure drowsy BP 150 by 90 pulse 124 SpO2 91 sugar 54 ETA 12 minutes"}
        case = client.post("/api/cases/GH-5EED01/reconcile", json=body, headers=EMT).json()["case"]
        assert case["atmist"]["vitals"]["glucose_mgdl"] == 54
        assert case["vitals_confirmed"] is True and case["readback"] is None
        assert "dextrose" in [i["id"] for i in case["scoring"]["esi"]["bay_prep"]]  # sugar 54 reaches triage


@pytest.mark.asyncio
async def test_known_down_providers_are_skipped_when_the_phone_has_the_transcript(monkeypatch):
    """A dead key must not cost a timeout on every handover once the phone is transcribing."""
    _dead_keys(monkeypatch)
    calls = []

    async def counting_groq(*_a, **_k):
        calls.append("groq")
        raise asr.ASRError("Groq Whisper HTTP 401: invalid_api_key")

    monkeypatch.setattr(asr, "_call_groq_whisper", counting_groq)
    first = await asr.transcribe_audio(b"\x1a\x45\xdf\xa3audio", "h.webm", "audio/webm", "pulse 118")
    assert calls == ["groq"] and first.transcript == "pulse 118"  # first time: found out it is down
    second = await asr.transcribe_audio(b"\x1a\x45\xdf\xa3audio", "h.webm", "audio/webm", "pulse 120")
    assert calls == ["groq"] and second.transcript == "pulse 120"  # now skipped straight to the phone's text
    # Without the phone's transcript it still tries (the key may have been fixed)
    with pytest.raises(asr.ASRError):
        await asr.transcribe_audio(b"\x1a\x45\xdf\xa3audio", "h.webm", "audio/webm", None)
    assert calls == ["groq", "groq"]


@pytest.mark.asyncio
async def test_phone_only_speech_never_reaches_the_cloud(monkeypatch):
    async def boom(*_a, **_k):
        raise AssertionError("no audio to send")

    monkeypatch.setattr(asr, "_call_groq_whisper", boom)
    out = await asr.transcribe_audio(asr.NO_AUDIO_MARKER, "h.webm", "audio/webm", "BP 90 by 60")
    assert out.provider == "phone-speech-recognition" and out.transcript == "BP 90 by 60"


def test_one_bad_clip_does_not_mark_a_working_key_down():
    with patch.object(ai_status, "_key_for", return_value="gsk_real"):
        ai_status.record_success("groq")
        ai_status.record_failure("groq", message="Groq Whisper HTTP 400: could not decode audio")
        assert ai_status.snapshot()["groq"]["state"] == "ok"
        assert not ai_status.is_down("groq")
        ai_status.record_failure("groq", message="Groq Whisper HTTP 429: rate limit")
        assert ai_status.is_down("groq")
