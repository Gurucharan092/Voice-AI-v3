"""Spoken numbers -> digits for English, Hindi, Tamil and Telugu (native script; English letters for English, Hindi and Tamil).

"ek sau chaudah" -> 114, "नब्बे" -> 90, "noothi naalu" -> 104, "one forty six" -> 146.
The original transcript is never changed: this makes a second copy used to find and check numbers.
A word that is not recognised is left alone, so a misheard number is flagged and never guessed.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Optional

HI_SCRIPT = """शून्य|एक|दो|तीन|चार|पांच,पाच|छह,छः,छे,छ|सात|आठ|नौ|दस|ग्यारह|बारह|तेरह|चौदह|पंद्रह,पन्द्रह|सोलह|सत्रह|अठारह|उन्नीस
बीस|इक्कीस|बाईस,बाइस|तेईस,तेइस|चौबीस|पच्चीस,पचीस,पच्चिस,पच्छीस|छब्बीस|सत्ताईस,सत्ताइस|अट्ठाईस,अठाईस,अट्ठाइस|उनतीस,उन्तीस
तीस|इकतीस,इकत्तीस|बत्तीस|तैंतीस|चौंतीस|पैंतीस|छत्तीस|सैंतीस|अड़तीस|उनतालीस
चालीस,चालिस|इकतालीस|बयालीस,बयालिस|तैंतालीस|चौवालीस,चवालीस|पैंतालीस|छियालीस|सैंतालीस|अड़तालीस|उनचास
पचास,पच्चास,पच्छास|इक्यावन|बावन|तिरपन,तिरेपन|चौवन|पचपन|छप्पन|सत्तावन|अट्ठावन,अठावन|उनसठ
साठ,साथ|इकसठ|बासठ|तिरसठ,तिरेसठ|चौंसठ,चौसठ|पैंसठ|छियासठ|सड़सठ|अड़सठ|उनहत्तर
सत्तर|इकहत्तर|बहत्तर|तिहत्तर|चौहत्तर|पचहत्तर|छिहत्तर|सतहत्तर|अठहत्तर|उनासी,उन्यासी
अस्सी,अस्सि,आस्सी,आसी|इक्यासी|बयासी|तिरासी|चौरासी|पचासी|छियासी|सत्तासी|अट्ठासी,अठासी|नवासी
नब्बे|इक्यानवे,इक्यानबे|बानवे,बानबे|तिरानवे,तिरानबे|चौरानवे,चौरानबे|पचानवे,पंचानवे,पचानबे,पिचानवे,पिचानबे,पिच्चानवे|छियानवे,छियानबे|सत्तानवे,सत्तानबे|अट्ठानवे,अठानवे,अट्ठानबे,अठान्वे,अठन्वे,अट्ठान्वे|निन्यानवे,निन्यानबे"""
HI_ROMAN = """shunya|ek|do|teen|chaar|paanch|chhah,chhe|saat|aath|nau|das,dus|gyaarah|baarah|terah|chaudah|pandrah|solah|satrah|atharah|unnees
bees|ikkees|baais,bais|teis|chaubees|pachees|chhabbees|sattaais|atthaais,athais|untees,unatees
tees|ikattees,iktees|battees|taintees|chauntees|paintees|chhattees|saintees|adtees,artees|untaalees
chaalees|iktaalees|bayaalees|taintaalees|chauvaalees,chavaalees|paintaalees|chhiyaalees|saintaalees|adtaalees,artaalees|unchaas
pachaas|ikyaavan|baavan|tirpan|chauvan|pachpan|chhappan|sattaavan|atthaavan,athavan|unsath
saath,saatth|iksath|baasath|tirsath|chaunsath,chausath|painsath|chhiyaasath|sadsath,sarsath|adsath,arsath|unhattar
sattar|ikhattar|bahattar|tihattar|chauhattar|pachhattar,pichhattar|chhihattar|satahattar|athahattar|unaasi,unyaasi
assi|ikyaasi|bayaasi|tiraasi|chauraasi|pachaasi|chhiyaasi|sattaasi|atthaasi,athasi|navaasi
nabbe|ikyaanave,ikyaanve,ikyanbe|baanave,baanve,baanbe|tiraanave,tiraanve,tiraanbe|chauraanave,chauraanve|pachaanave,pachaanve,panchaanve|chhiyaanave,chhiyaanve|sattaanave,sattaanve|atthaanave,atthaanve,athanve|ninyaanave,ninyaanve"""
EN = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
EN_TENS = {w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}

TA_UNITS = {1: "onnu onru ஒன்னு ஒண்ணு ஒன்று", 2: "rendu irandu ரெண்டு இரண்டு", 3: "moonu moondru மூணு மூன்று மூனு மூன்றும் மூன்னும்",
            4: "naalu naangu நாலு நான்கு", 5: "anju ainthu அஞ்சு ஐந்து", 6: "aaru ஆறு", 7: "ezhu yezhu ஏழு",
            8: "ettu எட்டு", 9: "ombodhu ombathu onbathu onbadhu ஒம்பது ஒன்பது"}
TA_JOINED = {1: "yonnu யொன்னு யொண்ணு", 5: "yanju யஞ்சு", 6: "yaaru யாறு", 7: "yezhu யேழு", 8: "yettu யெட்டு",
             9: "yombodhu யொம்பது யொன்பது"}
# Tens and a unit that starts with a vowel, joined: இருபத்து + அஞ்சு = இருபத்தஞ்சு (25), தொண்ணூற்றி + எட்டு = தொண்ணூற்றெட்டு
TA_VOWEL_JOINED = {1: "ொன்னு ொண்ணு ொன்று", 5: "ஞ்சு ஞ்சி ைந்து", 6: "ாறு", 7: "ேழு", 8: "ெட்டு", 9: "ொம்பது ொன்பது"}
TA_WHOLE = {10: "pathu paththu பத்து", 11: "padhinonnu pathinonnu பதினொன்னு பதினொண்ணு பதினொன்று",
            12: "pannendu panendu pannirendu பன்னெண்டு பன்னிரண்டு", 13: "padhimoonu pathimoonu பதிமூணு பதிமூன்று",
            14: "padhinaalu pathinaalu பதினாலு பதினான்கு", 15: "padhinanju pathinanju பதினஞ்சு பதினைந்து",
            16: "padhinaaru pathinaaru பதினாறு", 17: "padhinezhu pathinezhu பதினேழு",
            18: "padhinettu pathinettu பதினெட்டு", 19: "pathombodhu pathombathu pathonbathu paththombodhu பத்தொம்பது பத்தொன்பது பத்தொம்போது",
            20: "iruvadhu irubadhu irupathu இருபது இருவது", 30: "muppadhu முப்பது", 40: "naapadhu naarpadhu நாப்பது நாற்பது",
            50: "aimbadhu ambadhu அம்பது ஐம்பது", 60: "aruvadhu arubadhu அறுபது அறுவது", 70: "ezhuvadhu ezhubadhu எழுபது எழுவது",
            80: "enbadhu embadhu எண்பது", 90: "thonnooru தொண்ணூறு"}
TA_PREFIX = {20: "iruvathi irubathi irupathi இருபத்தி இருவத்தி இருபத்து", 30: "muppathi முப்பத்தி முப்பத்து",
             40: "naapathi naarpathi நாப்பத்தி நாற்பத்தி நாற்பத்து", 50: "aimbathi ambathi அம்பத்தி ஐம்பத்தி ஐம்பத்து",
             60: "aruvathi arubathi அறுபத்தி அறுவத்தி அறுபத்து", 70: "ezhuvathi ezhubathi எழுபத்தி எழுவத்தி எழுபத்து",
             80: "enbathi embathi எண்பத்தி எண்பத்து", 90: "thonnoothi தொண்ணூத்தி தொண்ணூற்றி"}
TA_HUNDRED = {100: "nooru noothi nootri நூறு நூத்தி நூற்றி", 200: "irunooru iranooru irunoothi iranoothi இருநூறு எரநூறு இருநூத்தி எரநூத்தி இருநூற்றி",
              300: "munnooru munnoothi முன்னூறு முன்னூத்தி முன்னூற்றி"}

# Telugu, as the Telugu speech model writes it: "నూట ముప్పై ఐదు" -> 135, "అరవై ఒక" -> 61. A lone "ఒక" is "a", not 1.
TE_UNITS = {1: "ఒకటి ఒక", 2: "రెండు", 3: "మూడు", 4: "నాలుగు", 5: "ఐదు అయిదు", 6: "ఆరు", 7: "ఏడు", 8: "ఎనిమిది", 9: "తొమ్మిది"}
TE_WHOLE = {10: "పది", 11: "పదకొండు", 12: "పన్నెండు", 13: "పదమూడు", 14: "పద్నాలుగు పధ్నాలుగు", 15: "పదిహేను పదైదు", 16: "పదహారు",
            17: "పదిహేడు", 18: "పద్దెనిమిది పదెనిమిది", 19: "పంతొమ్మిది పందొమ్మిది"}
TE_TENS = {20: "ఇరవై", 30: "ముప్పై ముప్ఫై", 40: "నలభై నలబై", 50: "యాభై యాబై ఏభై", 60: "అరవై", 70: "డెబ్బై", 80: "ఎనభై ఎనబై", 90: "తొంభై తొంబై"}
TE_HUNDRED = {100: "నూట నూరు", 200: "రెండొందల రెండొందలు రెండువందల", 300: "మూడొందల మూడొందలు"}
TE_TIMES_HUNDRED = "వంద వందల వందలు"  # "రెండు వందల" = 2 x 100

# English numbers as the Tamil model writes them: "twenty eight" -> டுவென்ட்டி எயிட்
EN_IN_TAMIL_TENS = {20: "டுவென்ட்டி ட்வென்ட்டி டுவென்டி ட்வென்டி டுவெண்டி ட்வெண்டி ட்வெண்ட்டி", 30: "தர்ட்டி தேர்ட்டி", 40: "ஃபார்ட்டி ஃபோர்ட்டி",
                    50: "ஃபிஃப்டி பிஃப்டி ஃபிப்டி", 60: "சிக்ஸ்டி சிக்ஸ்ட்டி", 70: "செவன்டி செவென்டி செவன்ட்டி செவண்டி", 80: "எயிட்டி எய்ட்டி", 90: "நைன்டி நைன்ட்டி நைண்டி"}
EN_IN_TAMIL_UNITS = {1: "ஒன்", 2: "டூ", 3: "த்ரீ திரீ", 4: "ஃபோர்", 5: "ஃபைவ்", 6: "சிக்ஸ்", 7: "செவன் செவென்", 8: "எயிட் எய்ட்", 9: "நைன்"}

# Everyday words that look like numbers: "saath" (with), English "teen", "so", "तेरा" (yours) ...
# These count only when a unit follows ("teen minute") or inside a larger number ("ek sau teen").
AMBIGUOUS = {"do", "teen", "saath", "saat", "das", "dus", "nau", "bees", "tees", "chhe", "bais", "दो", "छे", "छ", "तेरा", "साथ"}
UNITS_AFTER = re.compile(
    r"\s*-?\s*(?:saal|sal|year|yr|minute|min\b|mins|ghant|hour|hr|percent|pratishat|%|by\b|bata\b|litre|liter|lit\b|mg\b|"
    r"nimi|vayas|vayad|साल|मिन|घंट|प्रतिशत|परस|बटा|बाय|लीटर|வய|நிமி|மணி|சதவீ|సంవత్స|ఏళ్|నిమిష|గంట|పర్సె|బై)", re.IGNORECASE)


def _fold(word: str) -> str:
    """Same key for spelling variants: chaalees / chalis / chaalis, பதினாறு / பதினாரு."""
    w = unicodedata.normalize("NFC", word.lower())
    if re.search(r"[a-z]", w):
        for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("dh", "th"), ("chh", "ch"), ("w", "v")):
            w = w.replace(a, b)
        return re.sub(r"(.)\1+", r"\1", w)
    w = unicodedata.normalize("NFD", w).replace("़", "")  # drop the nukta dot
    w = unicodedata.normalize("NFC", w).replace("ँ", "ं").replace("न्", "ं")  # पान्च = पांच
    if re.search(r"[ऀ-ॿ]", w):  # the Hindi model often drops the nasal dot or shortens a vowel: पैतीस = पैंतीस, चौवालिस = चौवालीस
        w = w.replace("ं", "").replace("ी", "ि").replace("ू", "ु")
    w = w.replace("ற", "ர").replace("ண", "ன").replace("ந", "ன")
    return re.sub(r"([க-ஹ])்\1", r"\1", w)


_UNIT, _WHOLE, _TENS, _HUNDRED = "unit", "whole", "tens", "hundred"  # what may follow what


def _build() -> dict[str, tuple[str, int, str]]:
    table: dict[str, tuple[str, int, str]] = {}

    def add(words: str, kind: str, value: int, lang: str) -> None:
        for w in words.replace(",", " ").split():
            table.setdefault(_fold(w), (kind, value, lang))

    for w, v in EN.items():
        add(w, _UNIT if 0 < v < 10 else _WHOLE, v, "en")
    for w, v in EN_TENS.items():
        add(w, _TENS, v, "en")
    for block in (HI_SCRIPT, HI_ROMAN):
        for v, words in enumerate(block.replace("\n", "|").split("|")):
            add(words, _UNIT if 0 < v < 10 else _WHOLE, v, "hi")
    add("तेरा", _WHOLE, 13, "hi")
    for src, kind in ((TA_UNITS, _UNIT), (TA_WHOLE, _WHOLE), (TA_PREFIX, _TENS), (TA_HUNDRED, _HUNDRED)):
        for v, words in src.items():
            # இருபது and இருபத்து fold to the same key, so a whole "twenty" may also take a unit
            add(words, _TENS if kind == _WHOLE and v >= 20 else kind, v, "ta")
    for src, kind in ((EN_IN_TAMIL_TENS, _TENS), (EN_IN_TAMIL_UNITS, _UNIT)):
        for v, words in src.items():
            add(words, kind, v, "en-ta")
    for tens, prefixes in TA_PREFIX.items():  # joined in one word: naapathiyaaru, முப்பத்திரெண்டு
        for p in prefixes.split():
            for src in (TA_UNITS, TA_JOINED):
                for v, words in src.items():
                    for u in words.split():
                        if p.isascii() == u.isascii():
                            add(p + u, _WHOLE, tens + v, "ta")
    for tens, prefixes in TA_PREFIX.items():
        for stem in {p[:-1] for p in prefixes.split() if not p.isascii() and p.endswith(("த்து", "த்தி", "ற்றி"))}:
            for v, ends in TA_VOWEL_JOINED.items():
                for e in ends.split():
                    add(stem + e, _WHOLE, tens + v, "ta-joined")
    for src, kind in ((TE_UNITS, _UNIT), (TE_WHOLE, _WHOLE), (TE_TENS, _TENS), (TE_HUNDRED, _HUNDRED)):
        for v, words in src.items():
            add(words, kind, v, "te")
    for w in ("hundred", "sau", "सौ", *TE_TIMES_HUNDRED.split()):
        table[_fold(w)] = (_HUNDRED, 0, "x")
    for w, v in (("एकसौ", 100), ("एकसो", 100), ("एक्सौ", 100), ("एक्सो", 100), ("दोसौ", 200), ("दोसो", 200)):
        table[_fold(w)] = (_HUNDRED, v, "hi")
    return table


_TABLE = _build()
assert sum(1 for _ in HI_SCRIPT.replace("\n", "|").split("|")) == 100
assert sum(1 for _ in HI_ROMAN.replace("\n", "|").split("|")) == 100
# Folding spelling variants together must never make two Hindi numbers look alike
assert all(_TABLE[_fold(w)][1] == v for v, words in enumerate(HI_SCRIPT.replace("\n", "|").split("|")) for w in words.split(",")), "two Hindi numbers fold alike"
# One English unit alone is not a number: "எஸ்பி டூ" is SpO2
_AMBIG = {_fold(w) for w in AMBIGUOUS} | {_fold(w) for words in EN_IN_TAMIL_UNITS.values() for w in words.split()}
_HUNDRED_HEARD_AS_SO = {_fold("सो"), "so"}
# "Hundred and ...": these words are never said alone, so with nothing readable after them they are no number
_HUNDRED_AND = {_fold(w) for w in ("నూట", "நூற்றி", "நூத்தி", "noothi", "nootri")}
# The Hindi full stop (।) is not part of a word: "सत्तानवे।" is 97
_WORD = re.compile(r"[A-Za-z]+|[ऀ-ॣ०-ॿ]+|[஀-௿]+|[ఀ-౿]+|\d+|[^\sA-Za-z\dऀ-ॣ०-ॿ஀-௿ఀ-౿]+|\s+")


def sounds_like(word: str) -> Optional[int]:
    """The number a misheard word is closest to, such as बनावे -> 92 (बानवे). Only ever a suggestion."""
    key = _fold(word)
    if key[:1] == "आ":  # आतन्वे = अठानवे, 98
        key = "अ" + key[1:]
    if len(key) < 4 or key in _TABLE:
        return None
    best: dict[int, float] = {}
    like = lambda w: w.replace("ाई", "ि").replace("ई", "ि")  # noqa: E731  पच्चाईस sounds like पच्चीस (25), not पच्चास (50)
    for known, (kind, value, lang) in _TABLE.items():  # joined Tamil forms look like ordinary words (மருந்து), so they are never guessed
        if value >= 10 and kind != _HUNDRED and lang != "ta-joined" and known[0] == key[0] and abs(len(known) - len(key)) <= 2:
            best[value] = max(best.get(value, 0), SequenceMatcher(None, like(key), like(known)).ratio())
    ranked = sorted(best.items(), key=lambda x: -x[1])
    if not ranked or ranked[0][1] < 0.75 or (len(ranked) > 1 and ranked[0][1] - ranked[1][1] < 0.05):
        return None
    return ranked[0][0]


@dataclass
class NumberConversion:
    spoken: str
    value: int
    start: int  # position in the original text


def _parse(tokens: list[str], i: int) -> tuple[int, int, bool] | None:
    """(value, index after it, is it one lone ambiguous word?) for a number starting at token i."""

    def look(j: int):
        return _TABLE.get(_fold(tokens[j])) if j < len(tokens) and tokens[j].strip() else None

    def gap(j: int) -> int:  # skip one space or hyphen between the words of a number
        return j + 1 if j < len(tokens) and tokens[j] in (" ", "-") else j

    def below_hundred(j: int):
        t = look(j)
        if not t or t[0] == _HUNDRED:
            return None
        if t[0] == _TENS:
            nxt = look(gap(j + 1))
            if nxt and nxt[0] == _UNIT and nxt[2] == t[2]:
                return t[1] + nxt[1], gap(j + 1) + 1
        return t[1], j + 1

    first = look(i)
    if not first:
        return None
    kind, value, lang = first
    after = gap(i + 1)
    second = look(after)
    if kind == _HUNDRED:
        hundreds, end = (value or 100), i + 1
    elif kind == _UNIT and after < len(tokens) and (
        (second and second[0] == _HUNDRED and not second[1]) or (lang == "hi" and _fold(tokens[after]) in _HUNDRED_HEARD_AS_SO)
    ):
        hundreds, end = value * 100, after + 1
    elif lang == "en-ta" and value in (1, 2) and second and second[2] == "en-ta" and second[0] == _TENS:
        rest = below_hundred(after)  # ஒன் சிக்ஸ்டி = "one sixty", 160
        return value * 100 + rest[0], rest[1], False
    elif lang == "en" and value in (1, 2) and kind == _UNIT:
        # "one forty six", "one ten", "one oh four"
        if after < len(tokens) and tokens[after].lower() in ("oh", "o"):
            u = look(gap(after + 1))
            if u and u[0] == _UNIT and u[2] == "en":
                return value * 100 + u[1], gap(after + 1) + 1, False
        if second and second[2] == "en" and second[0] in (_TENS, _WHOLE) and second[1] >= 10:
            rest = below_hundred(after)
            return value * 100 + rest[0], rest[1], False
        return (value, i + 1, False) if value == 2 else None  # a lone "one" is usually not a number
    else:
        found = below_hundred(i)
        if kind == _UNIT and value == 1:
            return None  # "ek patient", "onnu"
        return found[0], found[1], found[1] == i + 1 and _fold(tokens[i]) in _AMBIG
    j = gap(end)
    if j < len(tokens) and tokens[j].lower() in ("and", "aur", "और"):
        j = gap(j + 1)
    rest = below_hundred(j)
    if rest:
        return hundreds + rest[0], rest[1], False
    if kind == _HUNDRED and _fold(tokens[i]) in _HUNDRED_AND:
        return None  # "నూట పజెనిమిది": "hundred and" + a misheard word is not 100
    return hundreds, end, False


def convert_numbers(text: str) -> tuple[str, list[NumberConversion]]:
    """Copy of the text with spoken numbers as digits, plus a list of what was converted."""
    tokens = _WORD.findall(text)
    out: list[str] = []
    found: list[NumberConversion] = []
    i = pos = 0
    while i < len(tokens):
        hit = _parse(tokens, i) if tokens[i].strip() and not tokens[i].isdigit() else None
        if hit:
            value, end, ambiguous = hit
            spoken = "".join(tokens[i:end])
            following = "".join(tokens[end:end + 4])
            if not ambiguous or UNITS_AFTER.match(following):
                out.append(str(value))
                found.append(NumberConversion(spoken, value, pos))
                pos += len(spoken)
                i = end
                continue
        out.append(tokens[i])
        pos += len(tokens[i])
        i += 1
    return "".join(out), found
