"""Spoken numbers in English, Hindi and Tamil. A wrong number here is a patient-safety bug."""

import pytest

from app.utils.number_words import HI_ROMAN, HI_SCRIPT, TA_JOINED, TA_PREFIX, TA_UNITS, TA_WHOLE, convert_numbers, sounds_like


def values(text):
    return [c.value for c in convert_numbers(text)[1]]


@pytest.mark.parametrize("text, expected", [
    ("BP one forty six over eighty four", [146, 84]),
    ("pulse one hundred and six", [106]),
    ("pulse one oh six", [106]),
    ("fifty-seven-year-old man", [57]),
    ("two hundred ten", [210]),
    # the two scripts Guru was given
    ("ek sau chhattees bata bayaasi", [136, 82]),
    ("chaunsath saal ki ek mahila", [64]),
    ("pulse ek sau chaudah, saans ki gati chhabbees", [114, 26]),
    ("SpO2 ikyaanave pratishat", [91]),
    ("gyaarah minute mein", [11]),
    ("Naapathi moonu vayasu", [43]),
    ("muppathi rendu nimisham", [32]),
    ("BP noothi naalu by arubathi aaru, pulse noothi rendu", [104, 66, 102]),
    ("pathombodhu, SpO2 thonnoothi ettu percent", [19, 98]),
    ("naapathi aaru dhaan, innum padhinaaru nimishathula", [46, 16]),
    # native script
    ("ब्लड प्रेशर एक सौ छत्तीस बटा बयासी है, पल्स एक सौ चौदह", [136, 82, 114]),
    ("पैंतीस मिनट पहले, छब्बीस", [35, 26]),
    ("BP நூத்தி நாலு by அறுபத்தி ஆறு", [104, 66]),
    ("பத்தொம்பது, தொண்ணூத்தி எட்டு", [19, 98]),
    # exactly as Whisper wrote Guru's own recordings
    ("एक सो चालिस भई आस्सी है, पल्स एक सो पांच", [140, 80, 105]),
    ("उमर पच्छास साल", [50]),
    ("दीपी एक सो चालिस भई आसी है। पल्स एक्सो पान्च", [140, 80, 105]),
    ("एक्सो पचास", [150]),  # was read as 50
    ("हम तेरा मिनेट में", [13]),
    ("நாப்பத்தியாரு தான் இருந்துச்சு", [46]),
    ("இன்னும் பதினாரு நிமிஷத்தில்", [16]),
    ("நாப்பத்தி மூன்றும் வயது", [43]),
    ("நூத்தி நாலு பை தொண்ணூத்தி ஆறு", [104, 96]),
])
def test_spoken_numbers(text, expected):
    assert values(text) == expected


@pytest.mark.parametrize("text", [
    "ek patient ka handover dena hai", "one patient on the way", "hamare saath family hai", "teen aged boy",
    "so we gave oxygen", "तेरा नाम क्या है", "oru patient", "do you copy",
    "SpO2 बनावे परसंट",  # a misheard 92: must stay unrecognised so it gets flagged, never guessed
])
def test_ordinary_words_are_not_numbers(text):
    assert values(text) == []


def test_misheard_numbers_are_only_suggested():
    assert sounds_like("बनावे") == 92  # how four models wrote Guru's "baanve"
    for word in ("पेशेंट", "पर्संट", "oxygen", "மருந்து", "ஆனா"):
        assert sounds_like(word) is None, word


def test_every_hindi_number_word():
    for block in (HI_SCRIPT, HI_ROMAN):
        for n, words in enumerate(block.replace("\n", "|").split("|")):
            if n < 2:
                continue
            for w in words.split(","):
                assert values(f"{w} minute") == [n], (w, n)
                assert values(f"ek sau {w}") == [100 + n], (w, n)


def test_every_tamil_number_below_hundred():
    for tens, prefixes in TA_PREFIX.items():
        for p in prefixes.split():
            for n, words in TA_UNITS.items():
                for u in words.split():
                    if p.isascii() == u.isascii():
                        assert values(f"{p} {u}") == [tens + n], (p, u)
                        assert values(p + u) == [tens + n], (p, u)
            for n, words in TA_JOINED.items():
                for u in words.split():
                    if p.isascii() == u.isascii():
                        assert values(p + u) == [tens + n], (p, u)
    for n, words in TA_WHOLE.items():
        for w in words.split():
            assert values(w) == [n], (w, n)


def test_digits_and_original_text_are_untouched():
    text = "BP 146 over 84, 300 milligrams"
    assert convert_numbers(text) == (text, [])
    converted, found = convert_numbers("pulse ek sau chaudah hai")
    assert converted == "pulse 114 hai" and found[0].spoken == "ek sau chaudah"
