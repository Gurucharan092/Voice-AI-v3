"""Two new patients in free speech, and the same kinds of mistakes in other words."""

import json
from pathlib import Path

import pytest

from app.schemas.handover import FieldStatus
from app.utils.fact_check import check_extraction

RUNS = json.loads((Path(__file__).parent / "fixtures" / "english_runs_2.json").read_text(encoding="utf-8"))
U, C, E = FieldStatus.UNCERTAIN, FieldStatus.CONFLICTING, FieldStatus.EXTRACTED


def real(name):
    return check_extraction(RUNS[name]["llama"], RUNS[name]["transcript"])


def check(text, **model):
    return check_extraction(model, text)


def test_gh_test_007():
    """"Her pulse is 110. Oh sorry, it is 118" was shown as a certain 110."""
    _, f = real("GH_TEST_007")
    assert f["vitals.pulse"].value == 118 and f["vitals.pulse"].corrected_from == [110]
    assert f["vitals.respiratory_rate"].value == 30  # "breeding rate"
    assert f["eta_minutes"].value == 12  # "in another 12 minutes"
    assert all(r.status in (E, FieldStatus.MISSING) for r in f.values())


def test_gh_test_007_first_take():
    """"BP is 188 128 over 76": the AI's 188/128 was one tap away, 128/76 was not offered."""
    data, f = real("GH_TEST_007_first_take")
    bp = f["vitals.blood_pressure"]
    assert bp.value == "128/76" and bp.status is U and "188/128" not in bp.alternatives
    assert f["vitals.pulse"].value == 118 and f["vitals.spo2"].value == 89
    assert any("188" in u for u in data.uncertainties)


def test_gh_test_008():
    _, f = real("GH_TEST_008")
    assert f["symptoms"].status is U and "right arm is broken with a cut on his head" in f["symptoms"].alternatives
    assert f["vitals.spo2"].value == 97 and f["vitals.spo2"].status is U  # "SPO 297": offered, never assumed
    assert f["medical_history"].value == ["takes blood pressure tablets"] and f["medical_history"].status is E


@pytest.mark.parametrize("words", [
    "pulse is 110, sorry 118", "pulse 110. Oh sorry, it is 118.", "pulse 110, no wait, sorry, 118", "pulse is 110 um sorry it's 118",
    "pulse 110, correction, 118", "pulse 110 actually 118", "pulse is 110. I mean 118.", "pulse 110, sorry, make that 118",
    "pulse 110 per minute, sorry, I think that should be 118", "pulse 110... okay sorry the machine now says 118",
])
def test_a_corrected_number_never_stays_certain(words):
    for said_by_ai in (110, 118, None):
        r = check(words, pulse=said_by_ai)[1]["vitals.pulse"]
        assert (r.value == 118 and r.corrected_from == [110]) or (r.status is C and r.value is None and set(r.alternatives) == {110, 118}), r


@pytest.mark.parametrize("words,bp", [("BP 130 over 80, oh sorry, it is 150 over 90", "150/90"), ("BP 130 over 80 I mean 150 over 90", "150/90")])
def test_corrected_blood_pressure(words, bp):
    assert check(words, blood_pressure="130/80")[1]["vitals.blood_pressure"].value == bp


def test_corrected_age_arrival_and_start_are_asked():
    _, f = check("34 year old woman, sorry, 43. Fever started 20 minutes ago, sorry, 40. Arriving in 12 minutes, sorry, 15.",
                 age=34, symptom_onset="20 minutes ago", eta_minutes=12)
    assert all(f[n].status is C and f[n].value is None for n in ("patient.age", "symptom_onset", "eta_minutes"))


@pytest.mark.parametrize("words", [
    "pulse is 96, sorry about the noise, SpO2 is 97", "pulse is 96. Actually he is 61 years old.", "pulse 96, breathing rate 18, sorry 20",
])
def test_sorry_about_something_else_changes_nothing(words):
    r = check(words, pulse=96)[1]["vitals.pulse"]
    assert r.value == 96 and r.status is E


@pytest.mark.parametrize("words,kept", [
    ("He has a fracture of the left leg and is bleeding heavily.", "fracture"), ("She collapsed at home", "collapsed"),
    ("there are burns on both hands", "burns"), ("ECG shows ST elevation", "ST elevation"), ("he is vomiting", "vomiting"),
])
def test_missed_injuries_and_signs_are_offered(words, kept):
    r = check(words, symptoms=[])[1]["symptoms"]
    assert r.status is U and any(kept in a for a in r.alternatives) and r.alternatives_heard


@pytest.mark.parametrize("words", ["no fracture and no bleeding", "he is not vomiting", "never had seizures", "no cuts"])
def test_denied_injuries_are_not_offered(words):
    assert check(words, symptoms=[])[1]["symptoms"].status is FieldStatus.MISSING


def test_injuries_the_ai_kept_are_not_asked_again():
    assert check("his right arm is broken", symptoms=["broken right arm"])[1]["symptoms"].status is E
    assert check("his arm is fractured", chief_complaint="fractured arm")[1]["symptoms"].status is FieldStatus.MISSING


def test_a_spoken_number_at_the_end_of_a_sentence_is_not_lost():
    data, _ = check("He is weak. The reading was 187.")
    assert any("187" in u for u in data.uncertainties)


def test_not_diabetic_is_kept_only_if_said():
    assert check("he is not diabetic", medical_history=["not diabetic"])[1]["medical_history"].value == ["not diabetic"]
    assert check("he takes tablets", medical_history=["not diabetic"])[1]["medical_history"].status is FieldStatus.MISSING


SECOND_TAKE_7 = 'A woman 34 years old had an asthma attack which started 25 minutes ago. She is very breathless, she has been having asthma since childhood. She is allergic to penicillin, BP is 128 over 76, breathing rate is 30, SPO2 is 89, she is awake and talking. pulse is 110 oh sorry it is 118 you are I have given a nebulizer and oxygen we will be arriving in hospital in another 12 minutes'
SECOND_TAKE_8 = 'a man 61 years old fell from a ladder 15 minutes ago right arm is broken with a cut in his head no known allergies he takes blood pressure tablets his BP is 152 over 94 his pulse is 96 breathing rate is 18 SPO2 is 97 he is in a confused state I have put a splint on his arm and a bandage on his head. We will be arriving in the hospital in another 7 minutes'


def test_second_takes_with_hardly_any_pauses():
    _, f = check(SECOND_TAKE_7)
    v = {k.split(".")[-1]: r for k, r in f.items()}
    assert (v["age"].value, v["blood_pressure"].value, v["respiratory_rate"].value, v["spo2"].value, v["eta_minutes"].value) == (34, "128/76", 30, 89, 12)
    assert v["pulse"].value == 118 and v["pulse"].corrected_from == [110]
    _, f = check(SECOND_TAKE_8)
    assert f["symptoms"].alternatives == ["right arm is broken with a cut in his head"]
    assert f["vitals.spo2"].value == 97 and f["eta_minutes"].value == 7


def test_the_spoken_event_is_offered_as_the_main_problem():
    """"had an asthma attack" became just "breathlessness" on the Mac."""
    said = "A woman 34 years old had an asthma attack which started 25 minutes ago."
    r = check(said, chief_complaint="breathlessness", symptoms=["breathlessness"], medical_history=["asthma since childhood"])[1]["chief_complaint"]
    assert r.status is U and r.alternatives == ["asthma attack"]
    assert check(said, chief_complaint="asthma attack")[1]["chief_complaint"].status is E


@pytest.mark.parametrize("words", ["fever, previous stroke", "fever, he had a stroke two years ago", "fever, no heart attack"])
def test_old_or_denied_events_are_not_the_main_problem(words):
    assert check(words, chief_complaint="fever")[1]["chief_complaint"].status is E


def test_bp_without_by_is_offered():
    r = check("BP 118 74, pulse 90")[1]["vitals.blood_pressure"]
    assert r.value == "118/74" and r.status is U
    assert check("BP 118. 74 year old man")[1]["vitals.blood_pressure"].value is None


def test_gh_test_009_a_patient_the_rules_had_never_seen():
    """Every value was right on the Mac, but GCS 13 had no field. BP178, SP02 and the arrival time needed a tap."""
    run = json.loads((Path(__file__).parent / "fixtures" / "english_run_3.json").read_text(encoding="utf-8"))["GH_TEST_009"]
    data, f = check_extraction(run["llama"], run["transcript"])
    assert f["vitals.gcs"].value == 13 and data.vitals.gcs == 13 and f["vitals.gcs"].status is E
    assert (f["vitals.blood_pressure"].value, f["vitals.spo2"].value, f["eta_minutes"].value) == ("178/96", 96, 7)
    assert f["chief_complaint"].value == "suspected stroke"  # the paramedic's own word
    assert [n for n, r in f.items() if r.status in (U, C)] == [] and not any("not used" in u for u in data.uncertainties)


@pytest.mark.parametrize("words,gcs", [("GCS 13/15", 13), ("GCS is 9 out of 15", 9), ("Glasgow coma scale 15", 15), ("GCS of 30", None), ("no numbers", None)])
def test_gcs(words, gcs):
    r = check(words)[1]["vitals.gcs"]
    assert (r.value if r.status is E else None) == gcs
