"""GH_TEST_006: the first Tamil recording in free speech, as the Tamil model wrote it on the Mac."""

import json
from pathlib import Path

import pytest

from app.schemas.handover import FieldStatus
from app.services.asr_service import Transcription
from app.services.handover_service import flag_hindi_tamil_numbers
from app.utils.fact_check import check_extraction
from app.utils.number_words import convert_numbers

HEARD = json.loads((Path(__file__).parent / "fixtures" / "mac_transcripts_006_to_008.json").read_text(encoding="utf-8"))["GH_TEST_006"]
# Llama's inventions, as shown on the Mac
LLAMA = {"sex": "female", "chief_complaint": "headache", "symptoms": ["headache", "confused"], "consciousness": "confused",
         "medical_history": ["diabetes"], "interventions": ["1 spray of epinephrine"], "pulse": 74, "respiratory_rate": 26,
         "eta_minutes": 8, "symptom_onset": "about 20 minutes ago"}


@pytest.fixture
def fields():
    _, f = check_extraction(LLAMA, HEARD)
    flag_hindi_tamil_numbers(f, Transcription.model_construct(language="ta"))
    return f


def test_a_man_is_not_shown_as_female(fields):
    assert "பெண்கள்" in HEARD  # "painkiller" was written as "women"
    r = fields["patient.sex"]
    assert r.status is FieldStatus.UNCERTAIN and r.value == "male"


def test_all_spoken_numbers_are_offered(fields):
    v = {k.split(".")[-1]: r.value if r.value is not None else (r.alternatives or [None])[0] for k, r in fields.items()}
    assert (v["age"], v["blood_pressure"], v["pulse"], v["respiratory_rate"], v["spo2"], v["eta_minutes"]) == (28, "118/74", 124, 26, 97, 8)


def test_what_was_said_is_offered_instead_of_the_inventions(fields):
    for name, want in (("chief_complaint", "bike accident"), ("symptoms", "broken bone: left"), ("vitals.consciousness", "awake"), ("interventions", "splint")):
        assert want in fields[name].alternatives and fields[name].alternatives_heard
        assert not {"headache", "confused", "1 spray of epinephrine"} & set(fields[name].alternatives)


def test_nothing_in_tamil_is_certain_yet(fields):
    assert not [n for n, r in fields.items() if r.status is FieldStatus.EXTRACTED]


@pytest.mark.parametrize("spoken,digits", [("டுவென்ட்டி எயிட்", "28"), ("செவன்டி ஃபைவ் வயசு", "75 வயசு"), ("எஸ்பி டூ 97", "எஸ்பி டூ 97")])
def test_english_numbers_in_tamil_letters(spoken, digits):
    assert convert_numbers(spoken)[0] == digits
