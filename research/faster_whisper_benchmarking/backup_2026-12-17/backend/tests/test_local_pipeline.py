"""The complete local pipeline, from recording to hospital board, with stand-ins for the two models."""

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

import app.services.handover_service as hs
from app.config import get_settings
from app.db import list_cases
from app.main import app
from app.schemas.handover import FieldStatus
from app.services.asr_service import Transcription
from app.services.llm_service import LLMService
from app.services.report_service import build_report
from app.utils.fact_check import check_extraction
from tests.test_service_asr import fake_service, tone  # noqa: F401
from tests.test_service_llm import EMPTY

EMT = {"Authorization": "Bearer emt-test-token"}
ER = {"Authorization": "Bearer er-test-token"}
client = TestClient(app)
CLEAR = "57 year old man, chest pain, started about 40 minutes ago. He is a known diabetic, no known allergies. Alert. " \
        "BP 148 by 82, pulse 106, respiratory rate 22, SpO2 93, sugar 186. Aspirin given. ETA 9 minutes."
CLEAR_ANSWER = {**EMPTY, "age": 57, "sex": "male", "chief_complaint": "chest pain", "symptom_onset": "about 40 minutes ago",
                "medical_history": ["diabetic"], "allergies": ["none"], "consciousness": "alert", "blood_pressure": "148/82",
                "pulse": 106, "respiratory_rate": 22, "spo2": 93, "blood_glucose": 186, "interventions": ["aspirin"], "eta_minutes": 9}


@pytest.fixture
def run(tone, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("MEDIA_DIR", str(tmp_path / "media"))
    get_settings.cache_clear()

    def go(text=CLEAR, answer=CLEAR_ANSWER, ratio=1.2, ollama_up=True):
        def handler(_):
            if not ollama_up:
                raise httpx.ConnectError("refused")
            return httpx.Response(200, json={"message": {"content": answer if isinstance(answer, str) else json.dumps(answer)}})

        asr = fake_service(text=text, ratio=ratio)
        real = asr._model.transcribe
        asr._model.transcribe = lambda audio, **o: _sure(real(audio, **o))
        monkeypatch.setattr(hs, "get_asr_service", lambda: asr)
        monkeypatch.setattr(hs, "get_llm_service", lambda: LLMService(transport=httpx.MockTransport(handler)))
        r = client.post("/api/handover/process", headers=EMT, files={"audio": ("call.wav", tone.read_bytes())})
        assert r.status_code == 200, r.text
        return r.json()

    def _sure(result):
        segments, info = result
        segments = list(segments)
        for s in segments:
            s.words = []
        return iter(segments), info

    return go


def confirm(draft, **body):
    return client.post(f"/api/drafts/{draft['id']}/confirm", headers=EMT, json=body)


def send(draft):
    return client.post(f"/api/drafts/{draft['id']}/send", headers=EMT)


def test_clear_handover_end_to_end(run, tone):  # noqa: F811
    d = run()
    assert d["needs_review"] == [] and d["status"] == "awaiting_confirmation"
    assert d["transcript"]["text"] == CLEAR  # kept exactly
    assert "DRAFT, NOT CONFIRMED" in d["report"]["text"] and "148/82 mmHg" in d["report"]["text"]
    assert [s["letter"] for s in d["report"]["sections"]] == ["A", "T", "M", "I", "S", "T"]
    assert list_cases() == []

    assert client.get(f"/api/drafts/{d['id']}/audio", headers=EMT).content == tone.read_bytes()

    done = confirm(d).json()
    assert done["status"] == "confirmed" and "CONFIRMED BY PARAMEDIC" in done["report"]["text"]
    assert done["fields"]["vitals.pulse"]["status"] == "paramedic_confirmed"
    assert list_cases() == []  # confirmed is not the same as sent

    case = send(d).json()
    a = case["atmist"]
    assert (a["age"], a["sex"], a["time_of_onset_min"], a["eta_min"], a["allergies"]) == (57, "M", 40, 9, ["none"])
    assert a["vitals"]["sbp"] == 148 and a["vitals"]["hr"] == 106 and a["vitals"]["avpu"] == "A"
    assert "history: diabetic" in a["injuries_findings"]
    assert case["vitals_confirmed"] is True and [c.id for c in list_cases()] == [case["id"]]
    assert send(d).status_code == 409 and len(list_cases()) == 1  # never twice


def test_unconfirmed_handover_cannot_be_sent(run):
    d = run()
    assert send(d).status_code == 409
    assert list_cases() == []


def test_conflict_must_be_decided(run):
    d = run(text=CLEAR + " Blood pressure 110 over 70.")
    assert d["needs_review"] == ["vitals.blood_pressure"]
    assert "CONFLICT: 148/82 mmHg or 110/70 mmHg" in d["report"]["text"]
    r = confirm(d)
    assert r.status_code == 409 and r.json()["detail"]["fields"] == ["vitals.blood_pressure"]
    done = confirm(d, decisions={"vitals.blood_pressure": "110/70"}).json()
    assert done["fields"]["vitals.blood_pressure"] == {
        "value": "110/70", "status": "paramedic_confirmed", "corrected_from": [], "alternatives": [],
        "alternatives_heard": True, "reason": None}


def test_paramedic_can_say_unknown_and_can_correct_anything(run):
    d = run(text=CLEAR + " Blood pressure 110 over 70.")
    done = confirm(d, decisions={"vitals.blood_pressure": None, "vitals.pulse": 110}).json()
    assert "Blood pressure: unknown" in done["report"]["text"]
    assert done["fields"]["vitals.pulse"]["value"] == 110 and done["fields"]["vitals.pulse"]["corrected_from"] == [106]
    v = send(d).json()["atmist"]["vitals"]
    assert v["sbp"] is None and v["hr"] == 110


@pytest.mark.parametrize("decisions", [{"vitals.pulse": 900}, {"vitals.pulse": "fast"}, {"vitals.blood_pressure": "high"}, {"nonsense": 1}])
def test_bad_decisions_are_refused(run, decisions):
    d = run()
    assert confirm(d, decisions=decisions).status_code == 409
    assert client.get(f"/api/drafts/{d['id']}", headers=EMT).json()["status"] == "awaiting_confirmation"


def test_lost_speech_must_be_checked_first(run):
    d = run(ratio=18.0)
    assert "vitals.pulse" in d["needs_review"]  # nothing from a damaged transcript is shown as certain
    assert "Check the recording" in d["report"]["text"]
    seen = {name: d["fields"][name]["value"] for name in d["needs_review"]}
    assert confirm(d, decisions=seen).status_code == 409
    assert confirm(d, decisions=seen, warnings_checked=True).status_code == 200


def test_ollama_down_still_gives_a_draft(run):
    """The transcript and the numbers found by the rules are shown, all marked for confirmation."""
    d = run(ollama_up=False)
    assert "Is it running" in d["extraction_error"] and d["models"]["language"] is None
    assert d["fields"]["vitals.pulse"]["value"] == 106 and "vitals.pulse" in d["needs_review"]


def test_unusable_model_answer_still_gives_a_draft(run):
    assert "No usable answer" in run(answer="{broken")["extraction_error"]


def test_number_whisper_was_unsure_of_needs_review(run, tone, monkeypatch):  # noqa: F811
    asr = fake_service(text="BP 146 by 84")  # its fake word "146" has probability 0.3
    monkeypatch.setattr(hs, "get_asr_service", lambda: asr)
    answer = {"message": {"content": json.dumps({**EMPTY, "blood_pressure": "146/84"})}}
    monkeypatch.setattr(hs, "get_llm_service", lambda: LLMService(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=answer))))
    d = client.post("/api/handover/process", headers=EMT, files={"audio": ("a.wav", tone.read_bytes())}).json()
    assert "vitals.blood_pressure" in d["needs_review"] and "unsure" in d["fields"]["vitals.blood_pressure"]["reason"]


def test_numbers_in_hindi_and_tamil_are_always_confirmed(run, monkeypatch):
    monkeypatch.setattr("app.services.asr_service.ASRService._detect", lambda self, samples: ("ta", 0.9))
    d = run()
    assert "vitals.pulse" in d["needs_review"] and "misheard" in d["fields"]["vitals.pulse"]["reason"]
    assert d["fields"]["vitals.pulse"]["value"] == 106


def test_timings_and_models_are_reported(run):
    d = run()
    t = d["timings"]
    assert t["total_ms"] >= t["asr_ms"] + t["llm_ms"] and t["slowest"]
    assert d["models"] == {"speech": "whisper fake", "language": "llama3.2:3b"} and d["peak_memory_mb"] >= 0


def test_access_rules(run):
    d = run()
    assert client.get(f"/api/drafts/{d['id']}").status_code == 401
    assert client.get(f"/api/drafts/{d['id']}", headers=ER).status_code == 403  # the hospital cannot see drafts
    assert send(d).status_code == 409
    for path in ("", "/audio"):
        assert client.get(f"/api/drafts/HD-NOPE{path}", headers=EMT).status_code == 404


def test_report_shows_what_is_missing_and_what_was_corrected():
    _, f = check_extraction({**EMPTY, "pulse": 101}, "pulse 110, correction, pulse 101")
    text = build_report(f, confirmed=False).text
    assert "Pulse: 101 per minute (corrected from 110 per minute)" in text
    assert "Blood pressure: not stated" in text and "Temperature" not in text


def test_the_start_time_is_confirmed_too_in_tamil():
    """Second run of GH_TEST_005 in the app: every number asked for a tap except "About 32 minutes ago"."""
    run = json.loads((Path(__file__).parent / "fixtures" / "tamil_app_run_1.json").read_text(encoding="utf-8"))
    for language, asked in (("ta", True), ("en", False)):
        _, fields = check_extraction(run["llama"], run["transcript"])
        hs.flag_hindi_tamil_numbers(fields, Transcription.model_construct(language=language))
        onset = fields["symptom_onset"]
        assert "32" in onset.value and (onset.status is FieldStatus.UNCERTAIN) is asked
    assert hs._decided("symptom_onset", "About 32 minutes ago") == "About 32 minutes ago"


def test_tamil_numbers_against_what_was_really_said():
    """Guru checked the recording: BP 104/86 and SpO2 94, not the 104/66 and 98 in the script."""
    from app.utils.text_metrics import number_accuracy
    from scripts.compare_asr import SCRIPT_NUMBERS

    run = json.loads((Path(__file__).parent / "fixtures" / "tamil_app_run_1.json").read_text(encoding="utf-8"))
    score = number_accuracy(SCRIPT_NUMBERS["ta"][1], run["transcript"])
    assert (score["correct"], score["total"], score["missing"], score["extra"]) == (8, 9, ["19"], [])


def test_gcs_reaches_the_hospital(run):
    d = run(text=CLEAR + " GCS is 13.")
    assert d["fields"]["vitals.gcs"]["value"] == 13 and "GCS" in d["report"]["text"]
    assert confirm(d).status_code == 200
    assert send(d).json()["atmist"]["vitals"]["gcs"] == 13
