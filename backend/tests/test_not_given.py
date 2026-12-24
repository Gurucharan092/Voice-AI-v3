"""A treatment that was NOT given must never be listed as given (GH_TEST_012: "ஆஸ்பிரின் கொடுக்கல")."""

import pytest

from app.extract import _rule_based_fallback_parse
from app.schemas.handover import FieldStatus
from app.utils.fact_check import check_extraction
from app.utils.not_given import TREATMENTS, _state
from app.utils.second_listen import compare_listens

# treatment, what was said, "no" = not given / "both" = given and not given were both said / "" = given or only mentioned
SAID = [
    ('aspirin', 'We did not give aspirin.', 'no'),
    ('aspirin', "We didn't give aspirin.", 'no'),
    ('aspirin', 'We didn’t give him any aspirin', 'no'),
    ('aspirin', 'Aspirin was not given.', 'no'),
    ('aspirin', 'Aspirin has not been given yet.', 'no'),
    ('aspirin', 'Aspirin not given, oxygen given.', 'no'),
    ('oxygen', 'Aspirin not given, oxygen given.', ''),
    ('oxygen', 'We did not give aspirin but we gave oxygen.', ''),
    ('oxygen', 'We did not give aspirin and gave oxygen.', ''),
    ('oxygen', 'We did not give aspirin or oxygen.', 'no'),
    ('oxygen', 'We did not give aspirin and oxygen.', 'no'),
    ('aspirin', 'We gave aspirin we did not give oxygen', ''),
    ('oxygen', 'We gave aspirin we did not give oxygen', 'no'),
    ('aspirin', 'We have given aspirin 300 mg.', ''),
    ('aspirin', 'We gave aspirin. He is not allergic to anything.', ''),
    ('aspirin', 'he is not conscious aspirin given', ''),
    ('oxygen', 'no allergies oxygen given', ''),
    ('oxygen', 'Patient was not put on oxygen.', 'no'),
    ('oxygen', 'SpO2 92 without oxygen.', 'no'),
    ('oxygen', 'SpO2 94 percent on oxygen.', ''),
    ('oxygen', 'oxygen did not help', ''),
    ('aspirin', 'He refused aspirin.', 'no'),
    ('aspirin', 'Patient has an aspirin allergy so we did not give aspirin.', 'no'),
    ('aspirin', 'Aspirin was given, sorry, not given.', 'no'),
    ('aspirin', 'Aspirin was not given, sorry, it was given.', 'both'),
    ('aspirin', 'We did not give aspirin at first but now given 300 mg.', 'both'),
    ('IV line', 'We could not get an IV line.', 'no'),
    ('IV line', 'IV line failed.', 'no'),
    ('IV line', 'IV line in place, aspirin not given.', ''),
    ('IV line', 'We were unable to place an IV line', 'no'),
    ('IV line', "I didn't give aspirin which was added to the IV line.", ''),
    ('aspirin', "I didn't give aspirin which was added to the IV line.", 'no'),
    ('aspirin', 'not only aspirin but also oxygen given', ''),
    ('aspirin', 'aspirin and oxygen given', ''),
    ('aspirin', "We haven't started oxygen. Aspirin 300 mg given.", ''),
    ('splint', 'No splint. Bandage applied.', 'no'),
    ('painkiller', 'No painkiller was given.', 'no'),
    ('painkiller', 'Painkiller given, patient is not talking', ''),
    ('dextrose', 'He has not eaten. Dextrose given.', ''),
    ('aspirin', 'एस्पिरिन नहीं दी है।', 'no'),
    ('aspirin', 'एस्पिरिन नहीं दिया', 'no'),
    ('aspirin', 'एस्पिरिन अभी तक नहीं दी', 'no'),
    ('aspirin', 'एस्पिरिन दी है, कोई एलर्जी नहीं है', ''),
    ('oxygen', 'ऑक्सीजन लगाया है एस्पिरिन नहीं दी', ''),
    ('aspirin', 'ऑक्सीजन लगाया है एस्पिरिन नहीं दी', 'no'),
    ('oxygen', 'एस्पिरिन नहीं दी ऑक्सीजन लगाया है', ''),
    ('oxygen', 'ऑक्सीजन नहीं लगाया', 'no'),
    ('oxygen', 'ऑक्सीजन नहीं लगा पाए', 'no'),
    ('oxygen', 'बिना ऑक्सीजन के SpO2 92', 'no'),
    ('aspirin', 'aspirin nahi diya', 'no'),
    ('aspirin', 'aspirin de diya hai allergy nahi hai', ''),
    ('oxygen', 'किसी दवाई से एलर्जी नहीं है ऑक्सीजन दिया है', ''),
    ('aspirin', 'ஆஸ்பிரின் கொடுக்கல', 'no'),
    ('aspirin', 'ஆஸ்பிரின் குடுக்கல', 'no'),
    ('aspirin', 'அஸ்பெரின் கொடுக்கவில்லை', 'no'),
    ('aspirin', 'ஆஸ்பிரின் இன்னும் கொடுக்கலை', 'no'),
    ('aspirin', 'ஐவி லைன் போட்டாச்சு. ஆஸ்பிரின் கொடுக்கல.', 'no'),
    ('IV line', 'ஐவி லைன் போட்டாச்சு ஆஸ்பிரின் கொடுக்கல', ''),
    ('IV line', 'ஆஸ்பிரின் கொடுக்கல ஐவி லைன் போட்டாச்சு', ''),
    ('IV line', 'ஐவி லைன் போடல', 'no'),
    ('IV line', 'ஐவி லைன் போட முடியல', 'no'),
    ('aspirin', 'ஆஸ்பிரின் கொடுக்கலாம்', ''),
    ('aspirin', 'ஆஸ்பிரின் கொடுத்துட்டோம் அலர்ஜி இல்ல', ''),
    ('oxygen', 'ஆக்ஸிஜன் கொடுக்கல', 'no'),
    ('oxygen', 'ஆக்ஸிஜன் கொடுத்தோம்', ''),
    ('painkiller', 'பெயின் கில்லர் கொடுக்கல', 'no'),
    ('painkiller', 'பெயிண்ட் கீழர் கொடுத்துட்டோம்', ''),
    ('aspirin', 'aspirin kudukkala', 'no'),
    ('aspirin', 'aspirin kuduthuttom allergy illa', ''),
    ('aspirin', 'ஆஸ்பிரின் கொடுத்தோம், சாரி, கொடுக்கல', 'no'),
    ('insulin', 'insulin potutu saapidala', ''),
    ('insulin', 'இன்சுலின் போட்டுட்டு சாப்பிடல', ''),
    ('aspirin', 'we did not give aspirin but oxygen was given', 'no'),
    ('aspirin', 'We did not give aspirin but we gave oxygen.', 'no'),
    ('oxygen', 'we did not give aspirin but oxygen was given', ''),
    ('aspirin', 'We did not give aspirin but gave adenosine.', 'no'),
    ('aspirin', 'Aspirin was not given. Now we gave oxygen.', 'no'),
    ('aspirin', 'Aspirin not given, then bandage applied.', 'no'),
    ('aspirin', 'Aspirin was not given earlier, but now we have given it.', 'both'),
    ('aspirin', 'एस्पिरिन नहीं दी अब ऑक्सीजन दिया है', 'no'),
    ('aspirin', 'एस्पिरिन नहीं दी, अब दी है', 'both'),
    ('aspirin', 'ஆஸ்பிரின் கொடுக்கல இப்ப ஆக்ஸிஜன் கொடுத்தோம்', 'no'),
    ('aspirin', 'ஆஸ்பிரின் கொடுக்கல, இப்ப கொடுத்துட்டோம்', 'both'),
    ('aspirin', 'ஆஸ்பிரின் கொடுக்கல, ஆக்ஸிஜன் கொடுத்தோம்', 'no'),
    ('aspirin', 'Aspirin, oxygen and fluids given.', ''),
    ('fluids', 'We did not give oxygen, fluids running.', ''),
    ('aspirin', 'Not breathing well, aspirin given', ''),
    ('oxygen', 'She was not responding, started oxygen', ''),
    ('IV line', 'Two IV lines placed, no other treatment given', ''),
    # GH_TEST_013 and sentences like it: the "not" belongs to the next treatment
    ('oxygen', "Sugar 112 Oxygen Pottage, Sorry, I didn't put the IV line.", ''),
    ('IV line', "Sugar 112 Oxygen Pottage, Sorry, I didn't put the IV line.", 'no'),
    ('oxygen', 'ஆக்சிஜன் போட்டாச்சு சாரி ஐவி லைன் போடலை', ''),
    ('IV line', 'ஆக்சிஜன் போட்டாச்சு சாரி ஐவி லைன் போடலை', 'no'),
    ('oxygen', 'ஆக்சிஜன் போட்டாச்சு சார் வில் போடல', ''),
    ('oxygen', 'ஆக்ஸிஜன் போட்டாச்சு சாரி இவ லைன் போடல', ''),
    ('oxygen', 'Oxygen given, sorry, IV line not placed.', ''),
    ('aspirin', 'Aspirin given, sorry, oxygen was not given.', ''),
    ('aspirin', 'Aspirin we did not give because of his allergy.', 'no'),
    ('aspirin', 'Aspirin and oxygen were not given.', 'no'),
    ('oxygen', 'Aspirin and oxygen were not given.', 'no'),
    ('aspirin', 'ஆஸ்பிரின் ஆக்ஸிஜன் ரெண்டும் கொடுக்கல', 'no'),
    ('oxygen', 'ஆக்ஸிஜன் இருக்கு ஐவி லைன் போடல', ''),
    ('oxygen', 'ऑक्सीजन दिया है सॉरी आई वी लाइन नहीं लगाई', ''),
    ('oxygen', 'ऑक्सीजन दिया है, सॉरी, नहीं दिया', 'no'),
    ('oxygen', 'oxygen started we did not give adenosine', ''),
    ('aspirin', 'aspirin and BP was not done', ''),
    ('splint', 'splint and bandage not applied', 'no'),
    ('oxygen', 'Oxygen was given, sorry, it was not given.', 'no'),
]


@pytest.mark.parametrize("name, said, want", SAID)
def test_reads_not_given(name, said, want):
    state = _state(TREATMENTS[name][1], said)[0]
    assert state == want if want else state in (None, "yes")


# What the Mac's own models heard in GH_TEST_012. Both Llama and the rules listed aspirin as given.
TAMIL_012 = "ஐவி லைன் போட்டாச்சு ஸ்பின் குடுக்கல இன்னும் பன்னெண்டு நிமிஷத்துல ஹாஸ்பிடலுக்கு வந்த"
ENGLISH_012 = "I didn't give aspirin which was added to the IV line. In 12 minutes we will come to the hospital"


@pytest.mark.parametrize("model", [{"interventions": ["IV line with unknown medication", "aspirin"]}, {}])
def test_real_recording_does_not_list_aspirin(model):
    data, f = compare_listens(model, TAMIL_012, ENGLISH_012)
    r = f["interventions"]
    assert not any("aspirin" in str(x) for x in [*(r.value or []), *r.alternatives, *data.interventions])
    assert any("IV line" in x for x in r.value)
    assert any("aspirin was NOT given" in u for u in data.uncertainties)


def test_english_aspirin_is_not_accepted_as_certain():
    data, f = check_extraction({"interventions": ["IV line", "aspirin 300 mg"]}, "IV line placed. We did not give aspirin 300 mg.")
    assert f["interventions"].status is FieldStatus.UNCERTAIN and f["interventions"].value == ["IV line"]
    assert "not listed as given" in f["interventions"].reason and data.interventions == ["IV line"]


def test_given_treatment_is_unchanged():
    data, f = check_extraction({"interventions": ["aspirin 300 mg"]}, "We gave aspirin 300 mg.")
    assert f["interventions"].status is FieldStatus.EXTRACTED and data.interventions == ["aspirin 300 mg"]


def test_two_listens_that_disagree_leave_the_choice_to_the_paramedic():
    _, f = compare_listens({"interventions": ["aspirin"]}, "ஆஸ்பிரின் கொடுக்கல", "We gave aspirin.")
    assert f["interventions"].value is None and f["interventions"].alternatives == ["aspirin"]


def test_misheard_name_still_warns():
    _, f = check_extraction({"interventions": []}, "ஸ்பின் குடுக்கல")
    assert f["interventions"].status is FieldStatus.UNCERTAIN and "something was NOT given" in f["interventions"].reason


@pytest.mark.parametrize("said", ["பெயின் கில்லர் கொடுக்கல", "ஆக்ஸிஜன் கொடுக்கல", "ऑक्सीजन नहीं लगाया", "पेन किलर नहीं दिया"])
def test_hindi_and_tamil_rules_do_not_list_it(said):
    data, f = check_extraction({}, said)
    assert not f["interventions"].value and not f["interventions"].alternatives and not data.interventions


def test_medicine_that_is_not_in_the_list():
    _, f = check_extraction({"interventions": ["adenosine 6 mg"]}, "We have not given adenosine 6 mg.")
    assert f["interventions"].value is None and f["interventions"].status is FieldStatus.UNCERTAIN


@pytest.mark.parametrize("said, want", [
    ("we did not give aspirin but oxygen was given", ["oxygen"]), ("aspirin was not given", []), ("aspirin given and oxygen started", ["aspirin", "oxygen"]),
    ("aspirin nahi diya", [])])
def test_older_rules(said, want):
    assert _rule_based_fallback_parse(said).treatments == want


TAMIL_013 = "சுகர் நூத்தி பனிரெண்டு ஆக்சிஜன் போட்டாச்சு சார் வில் போடல இன்னும் ஒரு நிமிஷத்துல ஹாஸ்பிடலுக்கு வந்துடுவோம்"
ENGLISH_013 = "Sugar 112 Oxygen Pottage, Sorry, I didn't put the IV line. we will come to the hospital in every minute"


def test_real_recording_keeps_the_oxygen():
    """The first version of this check said "oxygen was NOT given". It was given; the IV line was not."""
    data, f = compare_listens({"interventions": ["oxygen"]}, TAMIL_013, ENGLISH_013)
    assert data.interventions == ["oxygen"]
    notes = " ".join(data.uncertainties)
    assert "oxygen was NOT given" not in notes and "IV line was NOT given" in notes


def test_misheard_painkiller_that_was_not_given():
    """GH_TEST_014: Whisper writes "painkiller" as பெண்கள் (women). The screen listed it as given."""
    tamil = "பேண்டேஜ் போட்டிருக்காங்க பெண்கள் கொடுக்கல இன்னும் ஏழு நிமிஷத்துக்குள் ஹாஸ்பிடலுக்கு வந்துடுவோம"
    data, f = compare_listens({}, tamil, "Sugar 101, We have come to the hospital")
    assert data.interventions == ["bandage"] and "painkiller" not in f["interventions"].alternatives
    assert any("painkiller was NOT given" in u for u in data.uncertainties)
    data, _ = compare_listens({}, "பெண்கள் கொடுத்துட்டோம்", "we will come")
    assert data.interventions == ["painkiller"]
