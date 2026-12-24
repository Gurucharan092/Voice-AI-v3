"""Phrases written for these tests, not taken from a recording: injuries, negation and corrections in Hindi and Tamil."""

import json
from pathlib import Path

import pytest

from app.schemas.handover import FieldStatus
from app.services.asr_service import Transcription
from app.services.handover_service import flag_hindi_tamil_numbers
from app.utils.fact_check import check_extraction

E = FieldStatus.EXTRACTED


def check(text, **model):
    return check_extraction(model, text)[1]


@pytest.mark.parametrize("text,ai", [
    ("मरीज होश में नहीं है", "alert"), ("मरीज बेहोश है", "conscious"), ("patient hosh mein nahi hai", "alert"), ("நோயாளி சுயநினைவு இல்ல", "alert"),
    ("patient is not alert", "alert"), ("he is not conscious", "conscious"), ("he is unresponsive", "alert"),
    ("he is not responding to voice", "responds to voice"), ("she is barely conscious", "conscious"),
])
def test_not_awake_is_never_shown_as_awake(text, ai):
    r = check(text, consciousness=ai)["vitals.consciousness"]
    assert r.status is not E and r.value is None and r.alternatives and r.alternatives[0] != ai


@pytest.mark.parametrize("text,ai", [("alert but not oriented", "alert"), ("he is alert and talking", "alert"), ("मरीज होश में है", "alert"),
                                     ("he is unconscious", "unconscious"), ("not responding to voice", "not responding to voice")])
def test_a_right_answer_stays(text, ai):
    assert check(text, consciousness=ai)["vitals.consciousness"].value == ai


@pytest.mark.parametrize("text,wanted", [
    ("बायां पैर टूट गया है", "broken bone: left leg"), ("दाहिने हाथ में फ्रैक्चर है", "broken bone: right arm"), ("सिर पर चोट है", "injury: head"),
    ("बहुत खून बह रहा है", "bleeding"), ("उल्टी हुई", "vomiting"), ("दौरा पड़ा था", "seizure"), ("पेट में बहुत दर्द है", "abdominal pain"),
    ("வலது கால் உடைஞ்சு போச்சு", "broken bone: right leg"), ("தலையில அடி பட்டிருக்கு", "injury: head"), ("ரத்தம் வருது", "bleeding"),
    ("வாந்தி எடுத்தாங்க", "vomiting"), ("வலிப்பு வந்துச்சு", "seizure"), ("ரொம்ப வேர்க்குது", "sweating"),
])
def test_injuries_and_signs_are_offered(text, wanted):
    r = check(text)["symptoms"]
    assert r.status is FieldStatus.UNCERTAIN and r.alternatives == [wanted] and r.alternatives_heard


@pytest.mark.parametrize("text", ["उल्टी नहीं हुई", "दौरा नहीं पड़ा", "வாந்தி இல்ல", "चोट नहीं है", "ரத்தம் வரல"])
def test_denied_signs_are_not_offered(text):
    assert check(text)["symptoms"].status is FieldStatus.MISSING


def test_what_the_ai_already_has_is_not_asked_again():
    assert check("पैर टूट गया है", symptoms=["broken leg"])["symptoms"].alternatives == []


@pytest.mark.parametrize("text,name,wanted", [
    ("बाइक एक्सीडेंट हुआ", "chief_complaint", ["bike accident"]), ("दिल का दौरा पड़ा", "chief_complaint", ["heart attack"]),
    ("மரத்துல இருந்து விழுந்துட்டாரு", "chief_complaint", ["fall"]), ("शुगर की मरीज है", "medical_history", ["diabetes"]),
    ("बीपी की दवा लेते हैं", "medical_history", ["takes blood pressure medicine"]), ("पट्टी बांधी है", "interventions", ["bandage"]),
])
def test_events_history_and_treatment(text, name, wanted):
    f = check(text)
    assert f[name].alternatives == wanted
    assert f["vitals.blood_glucose"].status is FieldStatus.MISSING and f["vitals.blood_pressure"].status is FieldStatus.MISSING


def test_a_number_before_the_hindi_full_stop():
    assert check("एसपीओ टू सत्तानवे। पल्स एक सौ दस।")["vitals.spo2"].value == 97


@pytest.mark.parametrize("text,wrong", [("pulse एक सौ दस, सॉरी एक सौ अठारह", 110), ("பல்ஸ் நூத்தி பத்து சாரி நூத்தி பதினெட்டு", 110)])
def test_corrections(text, wrong):
    r = check(text, pulse=wrong)["vitals.pulse"]
    assert r.value == 118 and r.corrected_from == [110]


def test_denied_symptom_is_not_accepted_in_english():
    assert check("severe headache, no chest pain", symptoms=["headache", "chest pain"])["symptoms"].value == ["headache"]
    assert check("he has chest pain and no fever", symptoms=["chest pain"])["symptoms"].status is E


def test_bp_tablets_are_not_a_missing_reading():
    assert check("he takes blood pressure tablets")["vitals.blood_pressure"].status is FieldStatus.MISSING


@pytest.mark.parametrize("language", ["hi", "ta"])
def test_nothing_is_certain_in_hindi_or_tamil_yet(language):
    f = check("महिला, अस्थमा है, पल्स 90", sex="female", pulse=90, medical_history=["asthma"])
    flag_hindi_tamil_numbers(f, Transcription.model_construct(language=language))
    assert not [n for n, r in f.items() if r.status is E]
