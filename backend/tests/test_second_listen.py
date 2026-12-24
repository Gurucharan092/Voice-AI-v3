"""Two listens of five real recordings. "llama_stand_in" was written by hand, so this tests the comparison, not Llama.
The English versions come from Whisper Small (CPU, INT8) on the same recordings."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

import app.services.asr_service as asr_module
from app.schemas.handover import FieldStatus
from app.services.asr_service import ASRService
from app.utils.second_listen import compare_listens
from tests.test_service_asr import tone  # noqa: F401

RUNS = json.loads((Path(__file__).parent / "fixtures" / "two_listens.json").read_text(encoding="utf-8"))
E, U, C, M = FieldStatus.EXTRACTED, FieldStatus.UNCERTAIN, FieldStatus.CONFLICTING, FieldStatus.MISSING


def fields(name, words=True):
    r = RUNS[name]
    return compare_listens(r["llama_stand_in"] if words else {}, r["transcript"], r["english"])[1]


@pytest.mark.parametrize("name", RUNS)
@pytest.mark.parametrize("words", [True, False])
def test_nothing_is_ever_certain(name, words):
    assert not [n for n, r in fields(name, words).items() if r.status is E]


def test_tamil_010_gets_back_what_the_tamil_model_lost():
    f = fields("GH_TEST_010")
    assert "diabet" not in RUNS["GH_TEST_010"]["transcript"] and f["medical_history"].value == ["diabetic"] and f["allergies"].value == ["none"]
    v = {k.split(".")[-1]: r.value for k, r in f.items()}
    assert (v["age"], v["blood_pressure"], v["pulse"], v["spo2"], v["blood_glucose"], v["eta_minutes"]) == (52, "160/95", 108, 95, 210, 15)
    assert f["vitals.pulse"].corrected_from == [102]  # the English version lost "sorry, 108"


def test_a_place_heard_differently_is_shown_twice():
    assert fields("GH_TEST_010")["chief_complaint"].alternatives == ["fell down from his bed", "fall down the stairs"]


def test_hindi_011_shows_both_ages_and_never_only_the_old_pulse():
    f = fields("GH_TEST_011")
    assert f["patient.age"].status is C and f["patient.age"].alternatives == [52, 25]
    assert f["vitals.pulse"].value is None and f["vitals.pulse"].alternatives == [98, 92]
    assert f["vitals.blood_pressure"].value == "160/95"


def test_tamil_005_breathing_rate_is_found_and_the_doubtful_bp_is_shown_twice():
    f = fields("GH_TEST_005")
    assert f["vitals.respiratory_rate"].value == 19
    assert f["vitals.blood_pressure"].alternatives == ["104/86", "104/96"] and f["patient.sex"].alternatives == ["female", "male"]


def test_an_impossible_reading_is_not_offered():
    assert fields("GH_TEST_006")["vitals.spo2"].value == 97  # the second listen wrote "SPO2, 907"


def check(native, english, **model):
    return compare_listens(model, native, english)[1]


def test_an_unread_correction_leaves_no_single_old_value():
    r = check("पल्स बनावे सारी ठीकठाक", "Pulse 92 sorry")["vitals.pulse"]
    assert r.value is None and r.alternatives == [] and r.status is U


def test_allergy_against_no_allergy_must_be_typed():
    r = check("பென்சிலின் அலர்ஜி இருக்கு", "He has no drug allergies.", allergies=["none"])["allergies"]
    assert r.status is C and r.value is None and r.alternatives == [] and "penicillin" in r.reason


def test_left_and_right_are_never_merged():
    r = check("बायां पैर टूट गया है", "His right leg is broken.", symptoms=["right leg broken"])["symptoms"]
    assert len(r.value) == 2


def test_not_conscious_against_alert():
    r = check("मरीज होश में नहीं है", "The patient is conscious.", consciousness="conscious")["vitals.consciousness"]
    assert r.status is C and "not conscious" in r.alternatives


def test_his_or_her_in_the_translation_says_nothing_about_the_sex():
    assert check("பல்ஸ் 90", "His pulse is 90.")["patient.sex"].status is M


def test_ai_guesses_heard_by_nobody_are_dropped():
    f = check("பல்ஸ் 90", "Pulse is 90.", symptoms=["headache"], medical_history=["hypertension"], blood_pressure="120/80", temperature=37)
    assert all(f[n].status is M for n in ("symptoms", "medical_history", "vitals.blood_pressure", "vitals.temperature"))


def service(monkeypatch, language, name="fake", fail=False):
    calls = []

    class Model:
        def detect_language(self, audio, **o):
            return language, 0.9, [(language, 0.9), ("en", 0.05)]

        def transcribe(self, audio, **o):
            calls.append(o.get("task", "transcribe"))
            if fail and o.get("task") == "translate":
                raise RuntimeError("no")
            text = "Pulse is 90." if o.get("task") == "translate" else "பல்ஸ் 90"
            return iter([NS(start=0, end=1, text=text, avg_logprob=-.2, no_speech_prob=0, compression_ratio=1.1, words=[], seek=0)]), NS()

    s = ASRService(model_name=name)
    s._model = Model()
    monkeypatch.setattr(asr_module, "_speech_spans", lambda a: [(0.0, 1.0)])
    return s, calls


def test_second_listen_runs_for_tamil_only(monkeypatch, tone):  # noqa: F811
    s, calls = service(monkeypatch, "ta")
    assert s.transcribe(tone).english_text == "Pulse is 90." and "translate" in calls
    s, calls = service(monkeypatch, "en")
    assert s.transcribe(tone).english_text is None and "translate" not in calls


def test_a_failing_second_listen_keeps_the_transcript(monkeypatch, tone):  # noqa: F811
    r = service(monkeypatch, "ta", fail=True)[0].transcribe(tone)
    assert r.text == "பல்ஸ் 90" and r.english_text is None
    assert service(monkeypatch, "ta", name="large-v3-turbo")[0].transcribe(tone).english_text is None  # turbo cannot translate


# --- What the Mac heard, with what the real Llama made of it (copied from the results of 17 December)
MAC = json.loads((Path(__file__).parent / "fixtures" / "two_listens_mac.json").read_text(encoding="utf-8"))


def mac(name, **model):
    return compare_listens(model, MAC[name]["transcript"], MAC[name]["english"])[1]


def test_a_number_heard_once_never_becomes_a_dose():
    r = mac("GH_TEST_006", interventions=["pain killer (907)", "splint"])["interventions"]
    assert r.value == ["pain killer", "splint"] and "907" in r.reason
    r = check("ஆஸ்பிரின் முன்னூறு கொடுத்தோம்", "We gave 300 mg aspirin.", interventions=["300 mg aspirin"])["interventions"]
    assert r.value == ["300 mg aspirin"]  # heard in both


def test_mac_hindi_002_is_not_offered_half_a_blood_pressure():
    assert mac("GH_TEST_002")["vitals.blood_pressure"].value == "140/80"  # the second listen had 40/80


def test_lists_do_not_repeat_themselves():
    f = mac("GH_TEST_010", chief_complaint="fell down", symptoms=["vomit", "fall down"], consciousness="talking")
    assert f["symptoms"].value == ["vomit", "broken bone: right"]
    f = mac("GH_TEST_006", chief_complaint="broke leg", symptoms=["pain", "talking a little"], consciousness="talking a little")
    assert f["symptoms"].value == ["pain", "broken bone: left"]
    assert mac("GH_TEST_002", interventions=["Nebulizer", "Oxygen", "Oxygen therapy"])["interventions"].value == ["Nebulizer", "Oxygen"]
    f = mac("GH_TEST_005", symptoms=["confused", "talking"], consciousness="confused")
    assert "confused" not in f["symptoms"].value and "sweating" in f["symptoms"].value


def test_chest_pain_and_abdominal_pain_stay_apart():
    r = check("நெஞ்சு வலி", "He has chest pain and abdominal pain.", symptoms=["chest pain", "abdominal pain"])["symptoms"]
    assert r.value == ["chest pain", "abdominal pain"]


@pytest.mark.parametrize("name,wanted", [
    ("GH_TEST_010", {"patient.age": 52, "vitals.blood_pressure": "160/95", "vitals.pulse": 108, "vitals.spo2": 95, "vitals.blood_glucose": 210, "eta_minutes": 15}),
    ("GH_TEST_011", {"patient.age": 52, "vitals.blood_pressure": "160/95", "vitals.pulse": 98, "vitals.spo2": 95, "vitals.blood_glucose": 210, "eta_minutes": 15}),
    ("GH_TEST_005", {"patient.age": 43, "vitals.blood_pressure": "104/86", "vitals.pulse": 102, "vitals.respiratory_rate": 19, "vitals.spo2": 94, "vitals.blood_glucose": 46, "eta_minutes": 16}),
    ("GH_TEST_006", {"patient.age": 28, "vitals.blood_pressure": "118/74", "vitals.pulse": 124, "vitals.respiratory_rate": 26, "vitals.spo2": 97, "eta_minutes": 8}),
    ("GH_TEST_002", {"patient.age": 50, "vitals.blood_pressure": "140/80", "vitals.pulse": 105, "vitals.respiratory_rate": 25, "vitals.spo2": 92, "vitals.blood_glucose": 150, "eta_minutes": 13}),
])
def test_every_spoken_number_is_first_on_the_screen(name, wanted):
    f = mac(name)
    for n, value in wanted.items():
        assert (f[n].value if f[n].value is not None else f[n].alternatives[0]) == value, n
