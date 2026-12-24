"""Checks in all four languages, from real recordings (20 December 2026: Hindi HI-1..5, Tamil free speech, GH_TEST_013).
Numbers and "not given" stay plain rules: they must never guess."""
import pytest

from app.utils.fact_check import check_extraction
from app.utils.not_given import not_given
from app.utils.number_words import convert_numbers, sounds_like


@pytest.mark.parametrize("spoken, digits", [
    ("நூற்றி இருபத்தஞ்சு", "125"),       # free speech: pulse 120, sorry 125
    ("அறுபத்தஞ்சி வயசு", "65 வயசு"),
    ("தொண்ணூற்றெட்டு பர்சன்ட்", "98 பர்சன்ட்"),
    ("முப்பத்தேழு", "37"),
    ("இருபத்தாறு", "26"),
    ("एक सौ पैतीस", "135"),              # HI-1: the nasal dot was dropped
    ("चौवालिस साल", "44 साल"),           # HI-5: short i
    ("अट्ठाईस साल", "28 साल"),
])
def test_number_spellings(spoken, digits):
    assert convert_numbers(spoken)[0] == digits


def test_misheard_twenty_five_is_only_a_suggestion():
    assert sounds_like("पच्चाईस") == 25  # HI-2, not 50
    assert sounds_like("मरुन्दु") is None and sounds_like("மருந்து") is None


@pytest.mark.parametrize("text, name", [
    ("हमने इव लाइन लगाने की कोशिश की अः ल लेकिन नहीं लगा पाए हम दस मिनट पे हॉस्पिटल पहुंचाएंगे", "IV line"),  # HI-1
    ("ब्लीडिंग की वजह से हमने आसप्रीन नहीं दिया है सिर्फ इव फ्लूइड शुरू किय है", "aspirin"),               # HI-4
    ("ஆக்ஸிஜன் போட்டாச்சு சிர் இவ லைன் போடல இன்னும் முப்பது நிமிஷத்தில்", "IV line"),                    # GH_TEST_013
])
def test_not_given_in_real_transcripts(text, name):
    assert name in not_given(text)


def test_iv_line_put_is_not_denied():
    assert "IV line" not in not_given("हमने इव लाइन लगाई है")
    assert not_given("हमने इव लाइन लगाई है") == {}


def test_fluids_given_in_hindi_is_not_denied():
    assert "fluids" not in not_given("ब्लीडिंग की वजह से हमने आसप्रीन नहीं दिया है सिर्फ इव फ्लूइड शुरू किय है")


@pytest.mark.parametrize("text, field, value", [
    ("पटिंट होश में है दप एक सौ चालीस बई अस्सी है पल्स एक सौ पाँच", "vitals.blood_pressure", "140/80"),  # GH_TEST_002
    ("सास की गतिी पच्चीस शुगर एक सौ पचास", "vitals.respiratory_rate", 25),
    ("पल्स एक सौ बारह सॉरी एक सौ अठारह है स्प टू पिचानवे पर्सेंट है", "vitals.spo2", 95),             # HI-4
])
def test_hindi_labels_as_the_phone_writes_them(text, field, value):
    _, fields = check_extraction({}, text)
    r = fields[field]
    assert value in ([r.value] + list(r.alternatives))


# --- Telugu, as the Telugu speech model wrote the 20 December recordings (TE-1..5) ---
@pytest.mark.parametrize("spoken, digits", [
    ("ఒక ఇరవై ఎనిమిది సంవత్సరాల", "ఒక 28 సంవత్సరాల"),  # "ఒక" alone is "a"
    ("అరవై ఒక సంవత్సరాల", "61 సంవత్సరాల"),
    ("బిపి నూట ముప్పై ఐదు బై ఎనభై ఐదు", "బిపి 135 బై 85"),
    ("నూట పన్నెండు సారీ నూట పద్దెనిమిది", "112 సారీ 118"),
    ("రెండు వందల పది", "210"),
    ("పది నిమిషాల్లో", "10 నిమిషాల్లో"),
])
def test_telugu_numbers(spoken, digits):
    assert convert_numbers(spoken)[0] == digits


def test_hundred_and_a_misheard_word_is_no_number():
    assert convert_numbers("నూట పజెనిమిది")[0] == "నూట పజెనిమిది"  # TE-5: never "100"
    assert convert_numbers("நூற்றி சாரி")[0] == "நூற்றி சாரி"


TE1 = ("మేము ఒక ఇరవై ఎనిమిది సంవత్సరాల మేల్ పేషెంట్ ని తీసుకొస్తున్నాము ఇరవై నిమిషాల క్రితం ఇంట్లో ఫిట్స్ వచ్చాయి అలర్జీ ఏమీ లేదు "
       "వైటల్స్ బిపి నూట ముప్పై ఐదు బై ఎనభై ఐదు పల్స్ నూట పద్నాలుగు ఎస్పిఓటు తొంభై నాలుగు పర్సెంట్ షుగర్ నూట ఐదు "
       "మేము ఐవి లైన్ వేయడానికి ట్రై చేస్తాం కానీ కుదరలేదు మేము పది నిమిషాల్లో రీచ్ అవుదాం")
TE5 = ("పల్స్ నూట పన్నెండు సారీ నూట పద్దెనిమిది ఎస్పీఓటు తొంభై ఐదు పర్సెంట్ రూమ్ ఎయిర్లో షుగర్ నూట నలభై "
       "బ్లీడింగ్ వల్ల యాస్పిరిన్ ఇవ్వలేదు కేవలం ఐవీ ఫ్లూయిడ్ స్టార్ట్ చేశం మేము పద్నాలుగు నిమిషాలలో రీచ్ అవుతం")


def test_telugu_vitals_and_times():
    _, f = check_extraction({}, TE1)
    assert f["patient.age"].value == 28 and f["vitals.blood_pressure"].value == "135/85" and f["vitals.pulse"].value == 114
    assert f["vitals.spo2"].value == 94 and f["vitals.blood_glucose"].value == 105 and f["eta_minutes"].value == 10
    _, f = check_extraction({}, TE5)
    assert f["vitals.pulse"].value == 118 and 112 in [int(x) for x in f["vitals.pulse"].corrected_from]
    assert f["eta_minutes"].value == 14


def test_telugu_not_given():
    assert "IV line" in not_given(TE1)
    found = not_given(TE5)
    assert "aspirin" in found and "IV line" not in found and "fluids" not in found


def test_telugu_no_allergy_is_not_a_treatment_denial():
    assert not_given("అలర్జీ ఏమీ లేదు ఆమెకి డయాబెటీస్ లేదు ఆక్సిజన్ ఇస్తున్నాం") == {}


# --- Tamil spelling fixes, approved 21 December 2026 (GH_TEST_012..014, free speech) ---
def test_tamil_twelve_and_two_hundred_spellings():
    assert convert_numbers("பனிரெண்டு")[0] == "12" and convert_numbers("பன்னிரெண்டு")[0] == "12"
    assert convert_numbers("இரநூறு")[0] == "200"


def test_tamil_pulse_rate_is_pulse_not_breathing_rate():
    _, f = check_extraction({}, "பல்ஸ் ரேட் நூற்றி இருபது ரெஸ்பிரேட்டரி ரேட் இருபத்தி ரெண்டு")
    assert f["vitals.pulse"].value == 120 and f["vitals.respiratory_rate"].value == 22


def test_tamil_within_minutes_is_arrival():
    _, f = check_extraction({}, "பத்து நிமிஷத்துக்குள் ஹாஸ்பிட்டல் வந்துருவோம்")
    assert f["eta_minutes"].value == 10


def test_tamil_oxygen_spelled_with_cha():
    _, f = check_extraction({}, "ஆக்சிஜன் கொடுத்திருக்கோம்")
    assert "oxygen" in [*(f["interventions"].value or []), *f["interventions"].alternatives]


# --- English as the phone's Parakeet model writes it (numbers in words) ---
def test_hundred_then_a_lone_unit_is_not_read():
    assert convert_numbers("blood glucose one hundred one two")[0] == "blood glucose one hundred one two"  # 112 misheard
    assert convert_numbers("one hundred forty six or eighty four")[0] == "146 or 84"
    assert convert_numbers("BP one hundred twenty, two IV lines")[0] == "BP 120, 2 IV lines"


def test_tamil_tried_but_could_not():  # phone test 21 December: oxygen was suggested although it could not be given
    found = not_given("ஸ்ப்ளின்ட் போட்டிருக்கோம் ஆக்சிஜன் போட ட்ரை பண்ணோம் ஆனா முடியல இன்னும் பத்து நிமிஷத்துல வந்துருவோம்")
    assert "oxygen" in found and "splint" not in found


def test_hundred_and_a_misheard_number_word_is_not_100():  # Hindi phone test 21 December: sugar 118 shown as 100
    assert convert_numbers("शुगर एक सौ अ्ठारह")[0] == "शुगर एक सौ अ्ठारह"
    assert convert_numbers("पल्स एक सौ है")[0] == "पल्स 100 है"


def test_telugu_spellings_from_phone_test():  # Telugu phone test 21 December
    assert convert_numbers("నలభై మూదు")[0] == "43"  # మూదు = మూడు, 3
    assert convert_numbers("నూట ఎనభై మూదు")[0] == "183"
    assert convert_numbers("నూత నలభై రెండు")[0] == "142"  # నూత = నూట
    assert convert_numbers("షుగర్ నూటయాభై ఒకటి")[0] == "షుగర్ 151"  # joined in one word
    assert convert_numbers("నూతన పేషెంట్")[0] == "నూతన పేషెంట్"  # "new" is not a number
    assert convert_numbers("నూత పేషెంట్")[0] == "నూత పేషెంట్"  # hundred-and + nothing readable


def test_number_right_after_a_reading_is_asked():  # Telugu phone test 21 December: pulse 123, "సీ" (sorry), 142
    from app.utils.fact_check import check_number
    r = check_number("pulse", None, "పల్స్ 123 సీ 142 వాగత ఉంది")
    assert r.value is None and r.alternatives == [142, 123]
    assert check_number("pulse", None, "pulse 112 sugar 256").value == 112  # another label: not a correction
    assert check_number("spo2", None, "spo2 94 in 12 minutes").value == 94  # a time: not a correction


def test_two_ages_side_by_side_are_asked():  # English own recording ENG-3: "sixty one sixty nine year old"
    from app.utils.fact_check import check_number
    r = check_number("age", None, "a 61 69 year old female")
    assert r.value is None and r.alternatives == [69, 61]
    assert check_number("age", None, "BP 140/88, a 69 year old").value == 69  # a reading, not an age
    assert check_number("age", None, "we are bringing a 69 year old").value == 69


@pytest.mark.parametrize("text,expected", [
    ("ஒன் சிக்ஸ்டி போர் பி நீநேடி ஏஐட்", "164 பி 98"), ("சுகர் டூ நின்டீன்", "சுகர் 219"), ("பல்ஸ் சிக்ஸ்டி நைன்", "பல்ஸ் 69"),
    ("ஸ்போ டூ நீநேடி போர்", "ஸ்போ டூ 94"), ("वन फोर्टी बाय नाइंटी", "140 बाय 90"), ("शुगर टू नाइनटीन", "शुगर 219"),
    ("एसपीओ टू नाइंटी एट", "एसपीओ टू 98"), ("బీపీ వన్ ఫార్టీ బై నైంటీ", "బీపీ 140 బై 90"), ("పల్స్ వన్ హండ్రెడ్ ట్వంటీ", "పల్స్ 120"),
    ("స్పీఓ టూ నైంటీ ఫోర్", "స్పీఓ టూ 94"), ("போர் நடந்தது", "போர் நடந்தது")])
def test_english_numbers_in_indian_scripts(text, expected):  # Guru, 22 December: numbers are often said in English
    assert convert_numbers(text)[0] == expected


def test_second_phone_try_numbers():  # Tamil, 22 December 01:17
    assert convert_numbers("பல்ஸ் ஒன் ஹண்ட்ரட் நெய்டின்")[0] == "பல்ஸ் ஒன் ஹண்ட்ரட் நெய்டின்"  # 118 misheard: not 100
    assert convert_numbers("சுகர் டூ ஃபாட்டி ஃபை")[0] == "சுகர் 245"
    assert convert_numbers("164 பை எண்பத்திரண்டு")[0] == "164 பை 82"
    assert convert_numbers("இன்னும் எயிட் மினுட்ஸ்ல")[0] == "இன்னும் 8 மினுட்ஸ்ல"


def test_hindi_phone_try_spo2():  # 22 December 12:59: "एस पी ओ टो अतानवे", "एस पी ऑटो अतानवे"
    from app.utils.fact_check import check_number
    for t in ("एस पी ओ टो अतानवे परर्सेंट", "एस पी ऑटो अतानवे परसेंट", "सपो तो नाइनेटी आइट पर्सेंट"):
        assert check_number("spo2", None, convert_numbers(t)[0]).value == 98
    assert convert_numbers("ब्प ओन सिक्स्तीन बाय नाइनेटी ओन")[0] == "ब्प 116 बाय 91"


def test_hindi_phone_try_2_numbers():  # 22 December 13:15
    assert convert_numbers("एक उनचालीस साल")[0] == "एक 39 साल"
    assert convert_numbers("पल्स ओन हंडरेड एंड आइट")[0] == "पल्स 108"
    assert convert_numbers("ओन नॉट आइट")[0] == "108"
    assert convert_numbers("नॉट आइट")[0] == "नॉट आइट"


def test_hindi_phone_try_3_numbers():  # 22 December 13:30
    from app.utils.fact_check import check_number
    t = convert_numbers("बी पी एक सौ अतााईस बाई अस्सी पल्स के एक सौ आठ")[0]
    assert check_number("blood_pressure", None, t).value == "128/80" and check_number("pulse", None, t).value == 108
    assert convert_numbers("ब्प ओन त्वेंटी आइट बाई आइटी")[0] == "ब्प 128 बाई 80"


def test_unit_after_a_cut_english_tens_word_is_not_converted():
    # Test set, 22 December: the English model dropped the start of "forty five minutes ago" and wrote "Fty five minutes ago"
    from app.utils.number_words import convert_numbers
    assert convert_numbers("Fty five minutes ago")[0] == "Fty five minutes ago"
    assert convert_numbers("forty five minutes ago")[0] == "45 minutes ago"
    assert convert_numbers("for five days")[0] == "for 5 days"


def test_not_given_after_another_treatment_was_placed():
    # Phone try, 23 December: "placed" was about the IV line, and "We will..." starts a new sentence
    from app.utils.not_given import not_given
    assert "aspirin" in not_given("We have placed an IV line and aspirin not given We will reach the hospital in eight minutes.")
    assert not_given("We gave oxygen and aspirin.") == {}


def test_still_to_be_given_is_not_given():
    from app.utils.not_given import not_given
    assert "IV line" in not_given("ஐவி லைன் இன்னும் போடணும்")
    assert "oxygen" in not_given("ఆక్సిజన్ ఇవ్వాలి")
