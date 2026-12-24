"""Extraction service: local-only rule, error handling, and the fact check behind every value.

These tests use a stand-in for Ollama, so they need no model. scripts/check_llm.py runs the same
cases through the real one.
"""

import json
from pathlib import Path

import httpx
import pytest

from app.schemas.handover import FieldStatus
from app.services.llm_service import CloudModelError, LLMResponseError, LLMService, LLMUnavailableError
from app.utils.fact_check import check_extraction

HERE = Path(__file__).parent
CASES = json.loads((HERE / "llm_cases.json").read_text(encoding="utf-8"))
EMPTY = {"age": None, "sex": None, "chief_complaint": None, "symptom_onset": None, "symptoms": [], "medical_history": [],
         "allergies": [], "blood_pressure": None, "pulse": None, "respiratory_rate": None, "spo2": None,
         "blood_glucose": None, "temperature": None, "consciousness": None, "interventions": [], "eta_minutes": None,
         "unclear_statements": []}


def service(*answers, status=200, seen=None):
    replies = iter(answers)

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(json.loads(request.content))
        content = next(replies)
        content = content if isinstance(content, str) else json.dumps(content)
        return httpx.Response(status, json={"message": {"content": content}, "done_reason": "stop", "eval_count": 5})

    return LLMService(model="test-model", transport=httpx.MockTransport(handler))


def transcript_of(case):
    return case.get("transcript") or (HERE / case["transcript_file"]).read_text(encoding="utf-8")


def check(text, **model):
    return check_extraction({**EMPTY, **model}, text)


# --- patient data stays on this computer ---------------------------------------------------------
@pytest.mark.parametrize("url", ["https://api.groq.com", "http://192.168.1.5:11434", "http://localhost.evil.com", "http://8.8.8.8"])
def test_remote_servers_are_refused(url):
    with pytest.raises(CloudModelError):
        LLMService(url=url)


@pytest.mark.parametrize("model", ["gpt-oss:120b-cloud", "qwen3.5:cloud"])
def test_ollama_cloud_models_are_refused(model):
    with pytest.raises(CloudModelError):
        LLMService(model=model)


@pytest.mark.parametrize("url", ["http://127.0.0.1:11434", "http://localhost:11434", "http://[::1]:11434", "http://ollama:11434"])
def test_this_computer_is_allowed(url):
    LLMService(url=url)


# --- talking to Ollama ---------------------------------------------------------------------------
def test_request_uses_schema_and_digits():
    seen = []
    service(EMPTY, seen=seen).extract("pulse ek sau chaudah")
    assert seen[0]["format"]["type"] == "object" and seen[0]["options"]["temperature"] == 0
    assert "pulse 114" in seen[0]["messages"][1]["content"]


def test_invalid_json_is_retried_then_works():
    r = service("{broken", {**EMPTY, "pulse": 92}).extract("pulse 92")
    assert r.attempts == 2 and r.data.vitals.pulse == 92


def test_two_bad_answers_raise_a_clear_error():
    with pytest.raises(LLMResponseError, match="2 attempts"):
        service("{broken", "[]").extract("pulse 92")


def test_missing_model_says_what_to_run():
    with pytest.raises(LLMUnavailableError, match="ollama pull"):
        service("x", status=404).extract("pulse 92")


def test_ollama_not_running():
    def refuse(request):
        raise httpx.ConnectError("refused")

    svc = LLMService(transport=httpx.MockTransport(refuse))
    assert svc.status()["available"] is False
    with pytest.raises(LLMUnavailableError, match="Is it running"):
        svc.extract("pulse 92")


def test_empty_transcript():
    with pytest.raises(ValueError):
        service(EMPTY).extract("   ")


def test_original_transcript_is_kept_exactly():
    text = "  BP ek sau chaalees by assi,  sorry… "
    assert service(EMPTY).extract(text).transcript == text


# --- the fact check ------------------------------------------------------------------------------
def test_invented_vital_is_never_passed_on():
    data, f = check("Patient is weak, pulse 92", pulse=92, spo2=98, temperature=37.0)
    assert data.vitals.spo2 is None and data.vitals.temperature is None
    assert f["vitals.spo2"].status is FieldStatus.UNCERTAIN and f["vitals.spo2"].alternatives == [98]


def test_swapped_values_are_caught():
    data, f = check("57 male BP 146 over 84 pulse 106 SpO2 93", age=75, pulse=93, spo2=84, blood_pressure="146/84")
    # 93 was spoken as SpO2 and 84 as blood pressure, so neither is offered for the wrong field
    assert f["vitals.pulse"].value == 106 and f["vitals.spo2"].value == 93
    assert all(f[v].status is FieldStatus.UNCERTAIN and f[v].alternatives == [] for v in ("vitals.pulse", "vitals.spo2"))
    # 75 was never spoken: what was heard is kept, and still has to be confirmed
    assert f["patient.age"].status is FieldStatus.UNCERTAIN and f["patient.age"].value == 57
    assert data.vitals.blood_pressure == "146/84"


def test_conflict_is_kept_even_if_the_model_picks_one():
    data, f = check("BP 140 over 90. Pulse 88. BP 100 over 60.", blood_pressure="140/90", pulse=88)
    assert data.vitals.blood_pressure is None
    assert f["vitals.blood_pressure"].status is FieldStatus.CONFLICTING
    assert f["vitals.blood_pressure"].alternatives == ["140/90", "100/60"]


def test_same_value_twice_is_not_a_conflict():
    assert check("pulse 92, yes pulse 92", pulse=92)[1]["vitals.pulse"].status is FieldStatus.EXTRACTED


def test_correction_keeps_both_values():
    data, f = check("pulse 110, correction, pulse 101", pulse=110)
    assert data.vitals.pulse == 101 and f["vitals.pulse"].corrected_from == [110]


def test_number_the_model_missed_is_recovered_and_flagged():
    data, f = check("sugar 46")
    assert data.vitals.blood_glucose == 46 and f["vitals.blood_glucose"].status is FieldStatus.UNCERTAIN


def test_zero_is_not_unknown():
    _, f = check("Patient is weak", pulse=0)
    assert f["vitals.pulse"].value is None and f["vitals.pulse"].status is FieldStatus.UNCERTAIN


def test_or_between_bp_numbers_is_flagged():
    _, f = check("Blood pressure is 146 or 84", blood_pressure="146/84")
    assert f["vitals.blood_pressure"].value == "146/84" and f["vitals.blood_pressure"].status is FieldStatus.UNCERTAIN


def test_silence_about_allergies_is_not_no_allergies():
    data, _ = check("Patient is weak", allergies=["none"])
    assert data.allergies == [] and "allergies" in data.missing_fields


def test_missed_allergy_is_flagged():
    _, f = check("Avangalukku penicillin allergy irukku")
    assert f["allergies"].status is FieldStatus.UNCERTAIN


def test_invented_treatment_is_flagged():
    _, f = check("aspirin given", interventions=["aspirin", "adrenaline"])
    assert f["interventions"].status is FieldStatus.UNCERTAIN and f["interventions"].alternatives == ["adrenaline"]
    assert f["interventions"].value == ["aspirin"]


def test_onset_stays_approximate():
    data, _ = check("chest pain started about 40 minutes ago", symptom_onset="about 40 minutes ago")
    assert data.symptom_onset.minutes_ago == 40 and data.symptom_onset.approximate is True
    assert data.symptom_onset.as_stated == "about 40 minutes ago"


def test_onset_is_not_mistaken_for_arrival():
    _, f = check("pain started 40 minutes ago", eta_minutes=40)
    assert f["eta_minutes"].status is FieldStatus.UNCERTAIN


def test_fahrenheit_is_accepted():
    assert check("temperature 98.4", temperature=98.4)[0].vitals.temperature == 98.4


def test_native_script_labels():
    data, f = check("बीपी एक सौ चालीस बटा अस्सी, पल्स एक सौ पांच, सांस की गति पच्चीस, शुगर एक सौ पचास",
                    blood_pressure="140/80", pulse=105, respiratory_rate=25, blood_glucose=150)
    for v in ("blood_pressure", "pulse", "respiratory_rate", "blood_glucose"):
        assert f[f"vitals.{v}"].status is FieldStatus.EXTRACTED, v
    _, f = check("ரத்த அழுத்தம் 174-க்கு 98, நாடித் துடிப்பு 82, சுவாச வேகம் 18, ஆக்ஸிஜன் அளவு 96 சதவீதம். ரத்த சர்க்கரை 156",
                 blood_pressure="174/98", pulse=82, respiratory_rate=18, spo2=96, blood_glucose=156)
    for v in ("blood_pressure", "pulse", "respiratory_rate", "spo2", "blood_glucose"):
        assert f[f"vitals.{v}"].status is FieldStatus.EXTRACTED, v


def test_penicillin_in_tamil_is_not_a_woman():
    """பெண் (woman) is also the start of பெண்சிலின் (penicillin)."""
    assert check("பெண்சிலின் அலர்ஜி இருக்கு")[1]["patient.sex"].value is None
    assert check("ஒரு பெண் நோயாளி")[1]["patient.sex"].value == "female"


def test_misheard_hindi_bp_is_kept_but_must_be_confirmed():
    _, f = check("दीपी एक सो चालिस भई आसी है", blood_pressure="140/80")
    assert f["vitals.blood_pressure"].value == "140/80" and f["vitals.blood_pressure"].status is FieldStatus.UNCERTAIN


# --- mistakes Llama 3.2 3B really made ------------------------------------------------------------
REAL = json.loads((HERE / "llm_real_answers.json").read_text(encoding="utf-8"))["answers"]


def test_possible_stroke_never_becomes_stroke():
    assert check("61 year old, possible stroke", chief_complaint="stroke")[0].chief_complaint == "possible stroke"
    assert check("stroke lag raha hai", chief_complaint="stroke")[0].chief_complaint == "possible stroke"
    assert check("severe chest pain", chief_complaint="chest pain")[0].chief_complaint == "chest pain"


def test_arrival_time_is_not_used_as_start_time():
    data, f = check("BP 108 by 72. 13 minute mein pahunch jayenge.", symptom_onset="about 13 minutes ago", eta_minutes=13)
    assert data.eta_minutes == 13 and data.symptom_onset.minutes_ago is None
    assert f["symptom_onset"].status is FieldStatus.UNCERTAIN


def test_start_time_must_be_a_time():
    assert check("fell from a ladder", symptom_onset="fell from a ladder")[1]["symptom_onset"].status is FieldStatus.MISSING


def test_invented_dose_is_not_filled_in():
    data, f = check("IV saline start kar di hai", interventions=["IV saline, 1000ml"])
    assert data.interventions == [] and f["interventions"].alternatives == ["saline"]
    assert "1000ml" in f["interventions"].reason


def test_invented_history_is_not_filled_in():
    data, f = check("70 year old male, very weak", medical_history=["hypertension", "diabetes"])
    assert data.medical_history == [] and f["medical_history"].status is FieldStatus.UNCERTAIN


def test_invented_tamil_answers_are_not_filled_in():
    """The first real run of GH_TEST_005: all of this was shown as fact, and none of it was said."""
    run = json.loads((HERE / "pipeline_real_run_1.json").read_text(encoding="utf-8"))["GH_TEST_005"]
    s = {k: v["value"] for k, v in run["shown"].items()}
    data, f = check(run["transcript"], chief_complaint=s["chief_complaint"], symptoms=s["symptoms"], medical_history=s["medical_history"],
                    allergies=s["allergies"], consciousness=s["vitals.consciousness"], interventions=s["interventions"])
    assert data.chief_complaint is None and data.symptoms == [] and data.medical_history == [] and data.allergies == []
    assert data.vitals.consciousness is None
    assert "டேக்ஷ்ட்ரோஸ்" in str(data.interventions) or "dextrose" in f["interventions"].alternatives


def test_guesses_are_marked_as_not_heard():
    _, f = check("Patient is weak, BP 140 over 90. BP 110 over 70.", pulse=92, allergies=["milk"])
    assert f["vitals.pulse"].alternatives_heard is False and f["allergies"].alternatives_heard is False
    assert f["vitals.blood_pressure"].alternatives_heard is True


def test_real_hindi_transcript():
    run = json.loads((HERE / "pipeline_real_run_1.json").read_text(encoding="utf-8"))["GH_TEST_002"]
    data, f = check(run["transcript"])
    assert data.allergies == ["none"]
    assert "nebulizer" in f["interventions"].alternatives
    assert any("150" in u for u in data.uncertainties)  # the blood sugar, whose label Whisper misheard


def test_real_transcripts_from_the_model_comparison():
    runs = json.loads((HERE / "fixtures" / "compare_run_1.json").read_text(encoding="utf-8"))
    _, f = check(runs["GH_TEST_002__large-v3-turbo"])
    v = {k.split(".")[-1]: r.value for k, r in f.items()}
    assert (v["age"], v["blood_pressure"], v["pulse"], v["respiratory_rate"], v["blood_glucose"], v["eta_minutes"]) == (50, "140/80", 105, 25, 150, 13)
    assert f["vitals.spo2"].value is None and f["vitals.spo2"].alternatives == [92]
    _, f = check(runs["GH_TEST_005__itsskofficial_livewhisper-ta-medium"])
    v = {k.split(".")[-1]: r.value for k, r in f.items()}
    assert (v["age"], v["pulse"], v["respiratory_rate"], v["spo2"], v["blood_glucose"], v["eta_minutes"]) == (43, 102, 19, 94, 46, 16)


RUN_2 = json.loads((HERE / "fixtures" / "compare_run_2.json").read_text(encoding="utf-8"))


def test_hindi_recording_with_the_chosen_model():
    """Everything Guru said on GH_TEST_002 is found or offered, even if Llama returns nothing."""
    _, f = check(RUN_2["hi"])
    v = {k.split(".")[-1]: r.value if r.value is not None else r.alternatives for k, r in f.items()}
    assert v["age"] == 50 and v["sex"] == "female" and v["blood_pressure"] == "140/80" and v["pulse"] == 105
    assert v["respiratory_rate"] == 25 and v["blood_glucose"] == 150 and v["eta_minutes"] == 13
    assert v["spo2"] == [92] and v["symptom_onset"] == ["40 minutes ago"] and v["allergies"] == ["none"]
    assert v["chief_complaint"] == ["difficulty breathing"] and v["medical_history"] == ["asthma"] and v["consciousness"] == ["alert"]
    assert set(v["interventions"]) == {"nebulizer", "oxygen"}


def test_hindi_first_real_run_in_the_app():
    """Llama wrote "male", "4 minutes ago" and "cough". None was said, so none may be offered as one tap."""
    data, f = check(RUN_2["hi"], sex="male", symptom_onset="4 minutes ago", chief_complaint="cough", symptoms=["cough"])
    assert f["patient.sex"].value == "female" and f["patient.sex"].alternatives == [] and "male" in f["patient.sex"].reason
    assert f["symptom_onset"].alternatives == ["40 minutes ago"] and f["symptom_onset"].alternatives_heard
    assert f["chief_complaint"].alternatives == ["difficulty breathing"]


def test_tamil_recording_with_the_chosen_model():
    _, f = check(RUN_2["ta"])
    assert f["vitals.respiratory_rate"].value is None and "not understood" in f["vitals.respiratory_rate"].reason
    assert f["allergies"].alternatives == ["penicillin"] and f["symptom_onset"].value == "32 minutes ago"
    assert f["medical_history"].alternatives == ["on insulin"]  # said; "diabetes" would be a conclusion
    assert all(f[f"vitals.{v}"].status is FieldStatus.UNCERTAIN for v in ("blood_pressure", "pulse", "spo2", "blood_glucose"))


def test_tamil_first_real_run_in_the_app():
    run = json.loads((HERE / "fixtures" / "tamil_app_run_1.json").read_text(encoding="utf-8"))
    data, f = check_extraction(run["llama"], run["transcript"])
    # "confused" was said, Llama wrote "Alert": with a blood sugar of 46 this must never pass
    assert data.vitals.consciousness is None and "confused" in f["vitals.consciousness"].alternatives
    # Llama moved every reading one field along
    v = {k.split(".")[-1]: r for k, r in f.items()}
    assert (v["pulse"].value, v["spo2"].value, v["blood_glucose"].value, v["blood_pressure"].value) == (102, 94, 46, "104/86")
    assert all(v[x].alternatives == [] for x in ("pulse", "spo2", "blood_glucose", "respiratory_rate"))
    assert "not understood" in v["respiratory_rate"].reason and v["temperature"].status is FieldStatus.MISSING
    # an IV line was said, not IV fluids; "male" and "female" sound alike to this model
    assert not any("fluid" in str(x) for x in f["interventions"].alternatives + (f["interventions"].value or []))
    assert {"dextrose", "IV line"} <= set(f["interventions"].alternatives) and f["patient.sex"].alternatives == ["female", "male"]
    assert f["symptoms"].alternatives == ["sweating"] and data.chief_complaint is None


def test_denied_things_are_not_offered():
    assert check("ஆஸ்துமா இல்ல")[1]["medical_history"].status is FieldStatus.MISSING
    assert check("आस्मा नहीं है")[1]["medical_history"].status is FieldStatus.MISSING


def test_numbers_that_are_used_are_not_reported():
    data, _ = check("57 year old man, BP 146 over 84, pulse 106, SpO2 93, pain started 40 minutes ago", symptom_onset="40 minutes ago")
    assert not any("not used" in u for u in data.uncertainties)


def test_correct_translations_are_accepted():
    data, f = check("Saans lene mein bahut takleef hai. Nebulizer diya hai.", chief_complaint="difficulty breathing", interventions=["nebulizer"])
    assert data.chief_complaint == "difficulty breathing" and f["interventions"].status is FieldStatus.EXTRACTED


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_real_llama_answers_after_the_fact_check(case):
    """No wrong value may be shown as a fact, whatever the model wrote."""
    data, f = check_extraction(json.loads(REAL[case["id"]]), transcript_of(case))
    for name, want in case["expected"].items():
        got = data.symptom_onset.minutes_ago if name == "onset_minutes" else f[name].value
        assert got == want or (want is None and not got) or (got is None and f.get(name) and f[name].status is not FieldStatus.EXTRACTED), name
    for name, word in case.get("forbidden", {}).items():
        assert word not in json.dumps(f[name].value or ""), name


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_rules_alone_never_produce_a_wrong_number(case):
    """Worst case: the model returns nothing. Numbers recovered by the rules must still be right."""
    data, f = check(transcript_of(case))
    for name, want in case["expected"].items():
        if name in f and isinstance(want, (int, str)) and name not in ("patient.sex", "vitals.consciousness"):
            assert f[name].value == want or f[name].value is None, name
            assert f[name].value is not None, f"{name} not found"
        elif want is None and name in f:
            assert f[name].value is None, name
    for name in case.get("corrected", []):
        assert f[name].corrected_from, name
    for name in case.get("conflicting", []):
        assert f[name].status is FieldStatus.CONFLICTING
    for name in case.get("missing", []):
        assert name in data.missing_fields, name
