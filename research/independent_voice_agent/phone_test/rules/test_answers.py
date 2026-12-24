"""Spoken answers to the phone's questions, in all four languages. Run: python -m pytest research/independent_voice_agent/phone_test/rules/test_answers.py"""
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[3] / "backend"), str(HERE), str(HERE.parents[1] / "prototype")]
from phone_rules import answer, confirm, read  # noqa: E402

NUMBERS = [
    ("vitals.blood_pressure", "நூத்தி நாப்பது பை தொண்ணூறு", "ta", "140/90"), ("vitals.blood_pressure", "एक सौ चालीस बटा नब्बे", "hi", "140/90"),
    ("vitals.blood_pressure", "నూట నలభై బై తొంభై", "te", "140/90"), ("vitals.blood_pressure", "one forty over ninety", "en", "140/90"),
    ("patient.age", "அறுபத்தி ஒன்பது", "ta", 69), ("patient.age", "उनहत्तर साल", "hi", 69), ("patient.age", "అరవై తొమ్మిది", "te", 69), ("patient.age", "sixty nine", "en", 69),
    ("vitals.pulse", "நூத்தி இருபது", "ta", 120), ("vitals.pulse", "एक सौ बीस", "hi", 120), ("vitals.pulse", "నూట ఇరవై", "te", 120), ("vitals.pulse", "one twenty", "en", 120),
    ("vitals.spo2", "தொண்ணூத்தி நாலு", "ta", 94), ("vitals.spo2", "चौरानवे", "hi", 94), ("vitals.spo2", "తొంభై నాలుగు", "te", 94), ("vitals.spo2", "ninety four percent", "en", 94),
    ("eta_minutes", "பத்து நிமிஷம்", "ta", 10), ("eta_minutes", "दस मिनट", "hi", 10), ("eta_minutes", "పది నిమిషాలు", "te", 10), ("eta_minutes", "ten minutes", "en", 10),
    ("symptom_onset", "ரெண்டு மணி நேரம்", "ta", 120), ("symptom_onset", "बीस मिनट", "hi", 20), ("symptom_onset", "ముప్పై నిమిషాల క్రితం", "te", 30), ("symptom_onset", "twenty minutes", "en", 20),
    ("vitals.blood_glucose", "நூத்தி எண்பது", "ta", 180), ("vitals.blood_glucose", "दो सौ छप्पन", "hi", 256), ("vitals.blood_glucose", "నూట యాభై ఒకటి", "te", 151), ("vitals.blood_glucose", "two fifty six", "en", 256),
]


@pytest.mark.parametrize("name,text,language,value", NUMBERS)
def test_clear_number_answer_fills(name, text, language, value):
    r = answer(name, text, language)
    assert r["options"] == [value] and not r["ask"]


@pytest.mark.parametrize("name,text,language", [("vitals.pulse", "நூத்தி இருபது இல்ல நூத்தி முப்பது", "ta"), ("vitals.pulse", "पल्स बनावे", "hi"),
                                                ("patient.age", "sixty one sixty nine", "en"), ("vitals.pulse", "నూట పజెనిమిది", "te")])
def test_unclear_number_answer_is_never_a_silent_value(name, text, language):
    r = answer(name, text, language)
    assert r["ask"] or (len(r["options"]) == 1 and r.get("note"))  # a correction is shown with its note


@pytest.mark.parametrize("text,language", [("not checked", "en"), ("தெரியல", "ta"), ("पता नहीं", "hi"), ("చూడలేదు", "te")])
def test_skip(text, language):
    assert answer("vitals.pulse", text, language)["skip"]


@pytest.mark.parametrize("text,language,given,not_given", [
    ("ஆக்சிஜன் கொடுத்தோம்", "ta", ["oxygen"], []), ("ஆக்சிஜன் கொடுக்கல", "ta", [], ["oxygen"]),
    ("ऑक्सीजन और आईवी लाइन लगाई", "hi", ["oxygen", "iv line"], []), ("ఆక్సిజన్ ఇచ్చాం", "te", ["oxygen"], []),
    ("oxygen and aspirin given, no IV", "en", ["aspirin", "oxygen"], ["iv line"])])
def test_treatment_answer(text, language, given, not_given):
    r = answer("interventions", text, language)
    assert sorted(r["given"]) == sorted(given) and r["not_given"] == not_given


def test_first_phone_try_22_december():  # Tamil, A55: what went wrong when the phone first asked aloud
    r = answer("vitals.blood_glucose", "பத்தொன்பது", "ta")  # 219 with "two hundred" lost
    assert r["options"] == [19] and r["ask"] and "Unusual" in r["note"]
    assert answer("interventions", "கெஸ்ட்ன் அ திருப்பியும் ரிபேட் பண்ண முடியுமா", "ta")["repeat"]
    assert answer("interventions", "வலி மருந்து கொடுத்தாச்சு", "ta")["given"] == ["painkiller"]
    assert answer("interventions", "दर्द की दवा दी", "hi")["given"] == ["painkiller"]
    assert answer("interventions", "నొప్పి మందు ఇచ్చాం", "te")["given"] == ["painkiller"]
    assert answer("vitals.spo2", "எண்பத்தி ஆறு", "ta")["ask"] is False  # 86: low, but usual in asthma
    assert answer("vitals.spo2", "எழுபத்தி ஆறு", "ta")["ask"] is True  # 76


@pytest.mark.parametrize("name,text,value,ask", [  # second phone try, Tamil, 22 December 01:17
    ("eta_minutes", "எட்டு நிமிஷத்துல வந்துருவோம் ஹாஸ்பிடல் க்கு", 8, False), ("eta_minutes", "வந்துருவோம் ஏஐட் மினுட்ஸ்", 8, False),
    ("vitals.blood_pressure", "ப்ப ஒன் சிக்ஸ்டி நீன் பி ஏஐடி சிக்ஸ்", "169/86", False), ("vitals.blood_pressure", "நூத்தி அறுபத்தி நாலு பை எண்பத்திரண்டு", "164/82", False),
    ("vitals.pulse", "ஒன் ஒன் டூ", 112, True), ("vitals.blood_glucose", "போர்டி பைவ்", 45, True), ("vitals.pulse", "ஒன் ஹண்ட்ரட் எயிட்டின்", 118, False)])
def test_second_phone_try(name, text, value, ask):
    r = answer(name, text, "ta")
    assert r["options"] == [value] and r["ask"] is ask


def test_hundred_then_a_misheard_english_number_is_not_100():
    assert answer("vitals.pulse", "ஒன் ஹண்ட்ரட் நெய்டின்", "ta")["options"] == []


from phone_rules import history_heard, treatments_heard  # noqa: E402


@pytest.mark.parametrize("text,yes,no", [  # history said to be there, and said NOT to be there, in all four languages
    ("முன்னாடி ஹார்ட் ப்ராப்ளம் ஹிஸ்ட்ரி எதுவும் இல்லை ஆனா ப்ப க்கு மாத்திரை எடுத்திருக்காங்க", ["high blood pressure"], ["heart disease"]),
    ("முன்னாடி ஸ்ட்ரோக் எதுவும் கிடையாது பல்ஸ் 69 அவங்களுக்கு ஆஸ்மா இருக்கு", ["asthma"], ["stroke"]),
    ("ஆஸ்துமா இருக்கு சுகர் இல்ல", ["asthma"], []), ("சுகர் 245 ஸ்போ டூ 92", [], []),
    ("पहले से बीपी और शुगर की दवा चल रही है", ["diabetes", "high blood pressure"], []), ("कोई डायबिटीज नहीं है", [], ["diabetes"]), ("शुगर 256 पल्स 112", [], []),
    ("కిడ్నీ సమస్యకి మాత్రాలు వేసుతున్నాడు థైరాడ్ పేషెంట్ స్పలిిట్ ఇంకే వేయలేదు", ["kidney disease", "thyroid"], []), ("స్ట్రోక్ హిస్టరీ ఏమీ లేదు", [], ["stroke"]),
    ("షుగర్ బీపీ ఉంది", ["diabetes", "high blood pressure"], []),
    ("He has a history of high blood pressure and diabetes. He has no drug allergies", ["diabetes", "high blood pressure"], []),
    ("no known history of diabetes", [], ["diabetes"]), ("BP has dropped to 90/60", [], []), ("BP is 166/102", [], [])])
def test_history(text, yes, no):
    got_yes, got_no, _ = history_heard(text)
    assert sorted(got_yes) == sorted(yes) and got_no == no


@pytest.mark.parametrize("text,given", [("ஆக்ஸிஜன் போட்டிருக்கோம் ஆக்ஸ்பீரியன்ட் கொடுத்தாச்சு", ["aspirin", "oxygen"]), ("நெபிலைஸர் கொடுத்தோம்", ["nebulizer"]),
                                        ("அட்ரலின் கொடுத்தோம்", ["adrenaline"]), ("placed an IV canola", ["iv line"]), ("आई बी क नूला लगा दिया है", ["iv line"]),
                                        ("నొప్పి మందు ఇచ్చాం", ["painkiller"])])
def test_treatments_named(text, given):
    assert sorted(treatments_heard(text)[0]) == sorted(given)


@pytest.mark.parametrize("text,language", [("எதுவும் இல்லை", "ta"), ("कुछ नहीं", "hi"), ("ఏమీ లేదు", "te"), ("nothing", "en"), ("no allergies", "en")])
def test_nothing_answer(text, language):
    assert answer("allergies", text, language)["none"] and answer("medical_history", text, language)["none"]


def test_history_answer_third_phone_try():  # it failed with an error on the phone (22 December 01:32)
    r = answer("medical_history", "ஹார்ட் ப்ரோப்ளம் ஹிஸ்டரி இருக்கு அப்புறமா ஆஸ்மாவும் இருந்துச்சு", "ta")
    assert sorted(r["yes"]) == ["asthma", "heart disease"] and r["no"] == []


@pytest.mark.parametrize("text,yes,no", [("தலை சுத்திது வயிறு வலி இருக்கு", ["dizzy", "abdominal pain"], []), ("सीने में तेज़ दर्द और पसीना आना शुरू हुआ", ["chest pain", "sweating"], []),
                                         ("వాంతలు అయ్యాయి తల నొప్పి ఉంది", ["vomiting", "headache"], []), ("no chest pain, has fever", ["fever"], ["chest pain"]),
                                         ("நெஞ்சு வலி இல்லை ஆனா மூச்சு விட கஷ்டம்", ["breathing difficulty"], ["chest pain"])])
def test_symptoms(text, yes, no):
    from phone_rules import SYMPTOMS, items_heard
    got_yes, got_no, _ = items_heard(text, SYMPTOMS)
    assert sorted(got_yes) == sorted(yes) and got_no == no


def test_nothing_with_words_before():
    assert answer("medical_history", "कोई पुरानी बीमारी नहीं", "hi")["none"]
    assert not answer("medical_history", "ஆஸ்துமா இருக்கு", "ta").get("none")
    assert "slurred speech" not in __import__("phone_rules").items_heard("बोलने में मुश्किल हो रही है", __import__("phone_rules").SYMPTOMS)[0]


@pytest.mark.parametrize("name,text,value", [  # Hindi phone try, 22 December 12:59
    ("vitals.spo2", "सपो तो नाइनेटी आइट पर्सेंट", 98), ("vitals.spo2", "अठानवे पर्सेंट", 98), ("vitals.spo2", "प टू अतानवे पर्सेंट", 98),
    ("vitals.blood_pressure", "ब्प ओन सिक्स्तीन बाय नाइनेटी ओन", "116/91")])
def test_hindi_phone_try(name, text, value):
    r = answer(name, text, "hi")
    assert r["options"] == [value] and not r["ask"]


def test_cut_off_bp_answer_is_asked():
    assert answer("vitals.blood_pressure", "ब्प एक सौ सोलह बाई", "hi")["ask"]


@pytest.mark.parametrize("text", ["कुछ नहीं", "nothing", "எதுவும் இல்லை", "ఏమీ లేదు"])
def test_nothing_for_symptoms_and_treatment(text):
    assert answer("symptoms", text, "hi")["skip"] and answer("interventions", text, "hi")["skip"]


@pytest.mark.parametrize("name,text,value", [  # second Hindi try with questions, 22 December 13:15
    ("patient.age", "उनचालीस", 39), ("patient.age", "मरीज उनचालीस साल की है", 39), ("vitals.blood_pressure", "बी पी ओन फोर्टी सिक्स बाई आइटी थ्री", "146/83"),
    ("vitals.blood_pressure", "ब्प एक सौ छियालस बाई तिरासी है", "146/83"), ("vitals.pulse", "पल्स ओन हंडरेड एंड आइट", 108), ("vitals.pulse", "ओन नॉट आइट", 108),
    ("vitals.blood_glucose", "ओन सेवंटी नाइन", 179), ("vitals.spo2", "नाइनेटी सिक्स पर्सेंट", 96)])
def test_hindi_phone_try_2(name, text, value):
    r = answer(name, text, "hi")
    assert r["options"] == [value] and not r["ask"]


def test_hindi_handover_2_words():
    from phone_rules import SYMPTOMS, items_heard, treatments_heard
    assert "pain" in items_heard("दायन पैर में तेज़ दर्द है", SYMPTOMS)[0]
    assert "splint" in treatments_heard("स्प््रिंट लगा दिया है")[0]
    f = __import__("phone_rules").read(["पेनिसिलिन से अलर्जी है"], "hi")["fields"]["allergies"]
    assert f["options"] == ["penicillin"] and not f["ask"]


def test_hindi_phone_try_3():  # 22 December 13:30
    assert answer("interventions", "क्लीन ड्रेसिंग", "hi")["given"] == ["bandage"]
    assert answer("interventions", "मैंने क्लीन ड्रेसिंग अप्लाई किया है", "hi")["given"] == ["bandage"]
    assert __import__("phone_rules").treatments_heard("जले हुए हिस्से पर साफ़ ट्रेसिंग की है")[0] == ["bandage"]
    assert answer("medical_history", "उनको कुछ नहीं कोई बीमारी नहीं है", "hi")["none"]
    assert answer("symptoms", "वो पेन में हैं", "hi")["yes"] == ["pain"]
    assert answer("vitals.blood_pressure", "ब्प ओन त्वेंटी आइट बाय आइटी", "hi")["options"] == ["128/80"]
    r = answer("vitals.blood_pressure", "ब्प ओन त्वेंटी आइट बाय आइट है", "hi")
    assert r["options"] == ["128/80"] and r["ask"]
    for heard in ("उन्हें पेसिलिन से अलर्जी है", "उन्हें पेंेंसिलिन से अलर्जी है"):
        f = __import__("phone_rules").read([heard], "hi")["fields"]["allergies"]
        assert f["options"] == ["penicillin"] and not f["ask"]


# --- Test set of 22 December (AI voices with noise) ---
def test_english_teen_and_ty_numbers_are_a_question():
    f = read(["Thirteen minutes ago the patient fell. Pulse ninety. We will reach in fifteen minutes."], "en")["fields"]
    assert f["symptom_onset"]["ask"] and f["symptom_onset"]["options"] == [13, 30]
    assert f["eta_minutes"]["ask"] and f["eta_minutes"]["options"] == [15, 50]
    assert not f["vitals.pulse"]["ask"]  # 19 is not a usual pulse, so 90 stands


def test_epilepsy_and_unconscious_now_are_not_symptoms():
    f = read(["வலிப்பு நோய் இருக்கு. எந்த ரெஸ்பான்ஸும் இல்லை மயக்கத்தில் இருக்காங்க."], "ta")["fields"]
    assert not any("seiz" in o or "faint" in o for o in map(str, f["symptoms"]["options"]))


def test_fainted_and_fell_asks_the_main_problem():
    f = read(["முப்பது நிமிஷம் முன்னாடி திடீர்னு மயக்கம் போட்டு விழுந்துட்டாங்க"], "ta")["fields"]
    assert f["chief_complaint"]["ask"] and {"fall", "fainted"} <= set(f["chief_complaint"]["options"])


def test_fall_from_a_height_is_heard_as_a_fall():
    f = read(["பத்து நிமிஷம் முன்னாடி மாடியில இருந்து விழுந்துட்டாங்க"], "ta")["fields"]
    assert "Fall" in f["chief_complaint"]["words"]


def test_treatment_noted_as_not_given_leaves_the_list():
    f = read(["We have given a splint. A painkiller injection not given yet."], "en")["fields"]
    assert "painkiller" not in f["interventions"]["options"]


# --- The read-back reply ---
@pytest.mark.parametrize("text, language", [("சரி", "ta"), ("எல்லாம் கரெக்ட்", "ta"), ("हाँ सही है", "hi"), ("అవును సరే", "te"), ("Yes, correct", "en")])
def test_read_back_yes(text, language):
    assert confirm(text, language).get("yes")


@pytest.mark.parametrize("text, language", [("சரி இல்ல", "ta"), ("गलत है", "hi"), ("తప్పు", "te"), ("No", "en")])
def test_read_back_no_is_never_yes(text, language):
    r = confirm(text, language)
    assert r.get("no") and not r.get("yes")


@pytest.mark.parametrize("text, language, name, value", [
    ("பல்ஸ் நூத்தி இருபது", "ta", "vitals.pulse", 120), ("नहीं, उम्र अट्ठाईस है", "hi", "patient.age", 28),
    ("బీపీ తొంభై ఐదు బై అరవై", "te", "vitals.blood_pressure", "95/60"), ("No, the ETA is nine minutes", "en", "eta_minutes", 9)])
def test_read_back_correction_with_value(text, language, name, value):
    r = confirm(text, language)
    assert r["field"] == name and r["result"]["options"] == [value] and not r["result"]["ask"]


def test_read_back_detail_named_without_value_asks_for_it():
    r = confirm("pulse is wrong", "en")
    assert r["field"] == "vitals.pulse" and r["result"] is None


# --- Phone try with the read-back, 22 December evening ---
def test_main_problem_answer_uses_the_phone_words():
    assert answer("chief_complaint", "திடீர்ன்னு வலிப்பு வந்திருக்கு", "ta") == {"heard": "திடீர்ன்னு வலிப்பு வந்திருக்கு", "words": ["Seizure"], "ask": False}
    assert answer("chief_complaint", "పనిచేస్తూ ఇరవై నిమిషాల క్రితం సడన్గా కిందపడ్డాడు", "te")["ask"]  # a sudden fall: fall or fainting?
    assert answer("chief_complaint", "डायन पैर में शंप को ने काट लिया", "hi")["ask"]  # nothing named: never filled from a guess


@pytest.mark.parametrize("text, language, level", [
    ("Patient is conscious and looks confused and is following simple commands.", "en", ["confused"]),
    ("குரல் கொடுத்தா கண்ணு துறக்குறாரு", "ta", ["drowsy"])])
def test_consciousness_answer(text, language, level):
    assert answer("vitals.consciousness", text, language)["levels"] == level


def test_no_known_drug_allergies_misheard():
    assert answer("allergies", "Non drug allgies.", "en").get("none")


def test_english_no_belongs_to_the_next_item():
    r = answer("medical_history", "Past history is high blood pressure and no diabetes.", "en")
    assert r["yes"] == ["high blood pressure"] and r["no"] == ["diabetes"]


def test_hindi_bp_and_sugar_denied_together_when_asked_about_history():
    assert set(answer("medical_history", "उनको कोई आईबीपी और शुगर भी नहीं है", "hi")["no"]) == {"diabetes", "high blood pressure"}


def test_hindi_doubled_consonant_written_once():
    assert answer("vitals.spo2", "एसपीओ टू सतानवे पर्सेंट", "hi")["options"] == [97]


def test_reading_without_its_label_is_offered_as_a_question():
    f = read(["వైటల్స్ బపి నూట రెండు బై అరవై ఎనిమిది పల్స్ నూట ఇరవై నాలుగు ఎ తొంభై ఆరు పర్సెంట్"], "te")["fields"]
    assert f["vitals.blood_pressure"]["options"] == ["102/68"] and f["vitals.blood_pressure"]["ask"]
    assert f["vitals.spo2"]["options"] == [96] and f["vitals.spo2"]["ask"]


def test_suspected_stroke_is_not_a_past_stroke():
    f = read(["We are bringing in a 68 year old female with a suspected stroke. She has a history of hypertension."], "en")["fields"]
    assert "stroke" not in f["medical_history"]["options"]


# --- Scripted phone try, 23 December ---
def test_english_no_after_an_item_starts_the_next_one():
    r = answer("medical_history", "History of diabetes and high blood pressure No kidney disease.", "en")
    assert set(r["yes"]) == {"diabetes", "high blood pressure"} and r["no"] == ["kidney disease"]


def test_weakness_on_the_right_side():
    f = read(["Fifty minutes ago she had a sudden weakness on the right side and slurred speech."], "en")["fields"]
    assert "weakness on one side" in f["symptoms"]["options"]


def test_no_old_illness_is_none_known():
    f = read(["ఏ పాత జబ్బు లేదు ఏ అలర్జీ లేదు"], "te")["fields"]
    assert f["medical_history"]["options"] == ["none"]


def test_english_name_inside_tamil_keeps_the_no_after_it():
    f = read(["முன்னாடி ஸ்ட்ரோக் எதுவும் கிடையாது ஹார்ட் ப்ராப்ளம் ஹிஸ்ட்ரி இருக்கு"], "ta")["fields"]
    assert "stroke" not in f["medical_history"]["options"] and "stroke" in (f["medical_history"].get("denied") or [])


# --- Scripted phone try again, 23 December night ---
@pytest.mark.parametrize("text", ["இருபது நூத்தி இருபது", "நூத்தி நூத்தி இருபது"])
def test_number_said_again_after_a_cut_start(text):
    r = answer("vitals.pulse", text, "ta")
    assert r["options"] == [120] and not r["ask"]


@pytest.mark.parametrize("text", ["एक सौ बासठ", "एक सौ बाईसत", "एक सौ बायसठ ओ"])
def test_hindi_by_and_number_heard_as_one_word_is_offered(text):
    r = answer("vitals.blood_pressure", text, "hi")
    assert r["options"] == ["100/60"] and r["ask"]


@pytest.mark.parametrize("text", ["आवाज़ देने पर ही आँख खोलती है", "ही आम खोलती है"])
def test_hindi_opens_eyes_when_called(text):
    assert answer("vitals.consciousness", text, "hi")["levels"] == ["drowsy"]


@pytest.mark.parametrize("text", ["We have placed an IV line aspirin nod given.", "we have placed an IV line aspirin n given we will reach in eight minutes."])
def test_not_misheard_before_given(text):
    assert "aspirin" not in read([text], "en")["fields"]["interventions"]["options"]
