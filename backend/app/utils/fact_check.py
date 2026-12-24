"""Checks the model's answer against the transcript with plain rules: no AI decides here.

For each number the transcript is searched for the spoken label ("BP", "pulse", "saans ki gati").
  same value found once          -> extracted
  two values with "sorry/no"     -> the later value, with the earlier one kept in corrected_from
  two values, no correction said -> conflicting: both kept, none chosen
  model and transcript disagree  -> uncertain: both kept, none chosen
  value not in the transcript    -> uncertain: the model may have invented it
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from app.schemas.handover import FieldResult, FieldStatus, HandoverData, Patient, SymptomOnset, VitalSigns
from app.utils.not_given import check_not_given, denies_giving
from app.utils.number_words import UNITS_AFTER, _fold, convert_numbers, sounds_like

_IS = r"[\s:,=.-]*(?:(?:is|was|of|at|now|hai|level|reading|rate|the|about|around|ab|ippo|हैं?|है|अब|के|का|வந்து|வந்த)[\s:,]*){0,3}"
# Latin labels need a word boundary; Hindi / Tamil vowel signs break \b, so script labels do not use it
_LABELS = {
    "blood_pressure": r"(?:\b(?:bp|b\.p\.?|blood\s*pressure)(?![a-z])|बीपी|बी\s*पी|[दड]ीपी|(?<!\S)(?:ब्प|दप|[दड]ी?\s+पी)(?!\S)|ब्लड\s*प्रेशर|रक्तचाप|பிபி|ரத்த\s*அழுத்தம்|(?<!\S)(?:బీపీ|బిపి|బిపీ|బీపి)\S*|బి\s+పి|బ్లడ్\s*ప్రెష\S*)",
    "pulse": r"(?:\b(?:pulse(?:\s*rate)?|heart\s*rate|hr|nabz|naadi)\b|पल्स|नब्ज|பல்ஸ்(?:\s*ரேட்)?|பல்ச்(?:\s*ரேட்)?|ஹார்ட்\s*ரேட்|(?<![\u0B80-\u0BFF])பல்(?=\s)|நாடி(?:த்)?(?:\s*துடிப்பு)?|పల్స్|నాడి)",
    "respiratory_rate": r"(?:\b(?:respiratory\s*rate|resp(?:iration)?s?(?:\s*rate)?|(?:breathing|breeding|breading|breath)\s*rate|rr|sa+ns\s*ki\s*gati)\b|(?:सांस|साँस|सास)\s*की\s*(?:गति\S*|गती|गटी)|சுவாச\s*வேகம்|रेस्पिरेट\S*\s*रेट|(?:ரெஸ்\S*\s*)?(?<!பல்ஸ் )(?<!பல்ச் )(?<!ஹார்ட் )ரேட்|రెస్ప\S*\s*రేట\S*|శ్వాస\S*\s*రేట\S*)",
    "spo2": r"(?:\b(?:sp\s*o\s*2|spo\s*two|s\s*p\s*[o0]\s*(?:2|two|to|too)|sats?|saturation|oxygen\s*(?:level|saturation))\b|एसपीओ\s*(?:2|टू)|स्पी\s*ओ\s*टू|एस\s*पी\s*ओ\s*टू|(?<!\S)(?:एस|ए?स्?)\s*प[ीो]?\s*(?:ओ|हो)?\s*(?:टू|टु|ट|टो|ओटू|होट|2)(?!\S)|(?<!\S)एस\s*पी\s*(?:ऑटो|आटो)(?!\S)|(?<!\S)स्?पो\s*(?:टू|टो|तो)?(?!\S)|எஸ்\s*பி\s*(?:ஓட்டு\S*|(?:ஓ\s*)?(?:2|டூ|டு))|ஆக்ஸிஜன்\s*அளவு|(?<!\S)ఎస్\s*ప\S*(?:\s+(?:టు|టూ|ఓ\s*టు|ఓటు)(?!\S))?|(?<!\S)స్పీ\s*ఓ\S*(?:\s+(?:టు|టూ)(?!\S))?)",
    "blood_glucose": r"(?:\b(?:(?:blood\s*)?(?:glucose|sugar)|rbs|grbs|cbg)\b|(?:ब्लड\s*)?शुगर|ग्लूकोज़?|(?:ரத்த\s*)?சர்க்கரை|சுகர்|(?:பிளட்\s*)?(?:குளுக்கோஸ்|கலுக்கோஸ்)|(?:బ్లడ్\s*)?షుగర్|గ్లూకోజ్)",
    "gcs": r"(?:\b(?:gcs|g\.c\.s\.?|glasgow(?:\s+coma\s+(?:scale|score))?)(?![a-z])|ஜிசிஎஸ்|जीसीएस)",
    "temperature": r"(?:\b(?:temp(?:erature)?)\b|तापमान|टेम्परेचर|வெப்பநிலை|టెంపరేచర్)",
}
_BP_VALUE = r"(\d{2,3})\s*(/|-?\s*(?:by|over|upon|bata|or)\b|बटा|बता|बाय|भई|बाई|बई|ब(?=\s)|పై|బై|பை|பாய்|பி(?=\s*\d)|-?\s*க்கு)\s*(\d{2,3})(?!\d)"
_MISHEARD_BY = ("or", "भई", "बाई", "बई", "ब", "बता")  # what Whisper wrote for "over" / "by": the paramedic must confirm
_PATTERNS = {f: re.compile(label + _IS + (_BP_VALUE if f == "blood_pressure" else r"(\d{1,3}(?:\.\d+)?)" + (r"(?!\d)" if f == "gcs" else r"(?![\d/])")), re.I)
             for f, label in _LABELS.items()}
_AGE = re.compile(r"(\d{1,3})\s*-?\s*(?:years?|yrs?|saal|sal\b|vayas\w*|vayad\w*|साल|வயசு|வயது|old\b|[ஹ]?ஓல்ட்|ஹோல்ட்|இயர்|ईयर|इयर|సంవత్సర\S*|ఏళ్ల\S*|y/?o\b|(?:male|female|man|woman|m|f)\b)", re.I)
_ETA = re.compile(
    r"(?:(?:\beta\b|\bestimated\s+(?:time\s+of\s+)?arrival(?:\s+time)?\b)(?:\s+(?:to|at)\s+(?:the\s+)?(?:hospital|er|emergency)\b)?" + _IS + r"|\b(?:reach\w*|arriv\w*|there|hospital|with\s+you)\b[^.\d]{0,30}?\b(?:in|within)\s*(?:(?:about|around|approximately|another|the|next|maybe|under|less|than)\s+){0,3})(\d{1,3})\s*-?\s*min"
    r"|(\d{1,3})\s*(?:min\w*|[मम]ि?न\S*|மினி\S*|மின[ிு]ட்\S*|nimi\w*|நிமி\S*)\s*-?\s*(?:mein|me\b|la\b|में|ல)(?!\S*\s+(?:முன்|munn|पहले|pehle|ago|before))"
    r"|(\d{1,3})\s*(?:nimi\s+|நிமி\s+)?(?:nimishathu?(?:la|kk?ulla?)|நிமிஷத்து?(?:ல|க்குள்))"
    r"|(\d{1,3})\s*నిమిష\S*(?:లో|ల్లో)(?!\S)", re.I)
_CORRECTION = re.compile(
    r"\b(?:sorry|correction|actually|i\s*mean|no\s*,?\s*(?:wait|sorry|it)|rather|scratch\s*that|nahi+n?|galat|maaf|illa+i?|thappu)\b"
    r"|नहीं|माफ|गलत|सॉरी|सारी|இல்ல|தப்பு|சாரி|సారీ|సారి|కాదు|—\s*no\b", re.I)
# Clear signs that the speaker is taking back what was just said. "no" / "nahi" / "illa" also deny things, so not here.
_TAKES_BACK = r"(?:sorry|correction|actually|i\s*mean|scratch\s*that|no\s*,?\s*wait|सॉरी|सारी|माफ|சாரி|సారీ|సారి)"
RANGES = {"age": (0, 120), "pulse": (20, 250), "respiratory_rate": (4, 60), "spo2": (50, 100),
          "blood_glucose": (20, 1000), "temperature": (28, 113), "eta_minutes": (0, 240), "gcs": (3, 15)}
_SEX = {"female": r"\b(?:female|woman|lady|girl|mahila|aurat|ladki|she|her)\b|महिला|माइला|औरत|फ[\u093C]?[ीि]मेल|\u095E[ीि]मेल|लड़की|(?<![\u0B80-\u0BFF])(?:பெண்(?!சி|கள்)|பொண்ணு)|(?<![\u0C00-\u0C7F])(?:ఫీమేల్|ఫీమయిల్|ఫిమేల్|మహిళ|ఆమె|ఆవిడ)",
        "male": r"\b(?:male|man|gentleman|boy|aadmi|purush|ladka|he|his|him)\b|पुरुष|आदमी|मर्द|लड़का|(?<![\u0900-\u097F])मेल(?![\u0900-\u097F])|(?<![\u0B80-\u0BFF])(?:ஆண்|பையன்|மேன்(?![\u0B80-\u0BFF])|ஆம்பள)|(?<![\u0C00-\u0C7F])(?:మేల్|మెయిల్|పురుష\S*|అతడు|అతను|అతనికి)(?![\u0C00-\u0C7F])"}
_APPROX = re.compile(r"\b(?:about|around|approx\w*|roughly|nearly|almost|kari+b|kareeb|lagbhag|oru|sumaar|maybe)\b|करीब|लगभग|சுமார்|సుమారు|దాదాపు", re.I)
_ONSET = re.compile(r"(\d{1,3})\s*-?\s*(min|minute|मिन|நிமி|nimi|hour|hr|ghant|घंट|மணி|mani|నిమిష|గంట)", re.I)

REQUIRED = ("patient.age", "patient.sex", "chief_complaint", "symptom_onset", "vitals.blood_pressure", "vitals.pulse",
            "vitals.respiratory_rate", "vitals.spo2", "vitals.blood_glucose", "vitals.consciousness",
            "allergies", "interventions", "eta_minutes")


@dataclass
class Mention:
    value: Any
    start: int
    end: int
    doubtful: bool = False  # "146 or 84" is probably "over", but that is for the paramedic to say


def _mentions(field: str, text: str) -> list[Mention]:
    out: list[Mention] = []
    if field == "age":
        # ages only: "57-year-old", "65 female", never "saal pehle" (years ago)
        for m in _AGE.finditer(text):
            if not re.match(r"\s*(?:ago|pehle|back|munn)", text[m.end():m.end() + 8], re.I):
                out.append(Mention(int(m.group(1)), m.start(), m.end()))
        return out
    if field == "eta_minutes":
        return [Mention(int(next(g for g in m.groups() if g)), m.start(), m.end()) for m in _ETA.finditer(text)]
    if field == "spo2":
        # "SpO2 97" written as "SPO 297": 297 is impossible, 97 is probably right, the paramedic decides
        for m in re.finditer(r"\bs\s*p\s*o" + _IS + r"2(\d{2}|100)(?!\d)", text, re.I):
            out.append(Mention(int(m.group(1)), m.start(), m.end(), doubtful=True))
        if out:
            return out
    for m in _PATTERNS[field].finditer(text):
        if field == "blood_pressure":
            out.append(Mention(f"{m.group(1)}/{m.group(3)}", m.start(), m.end(), m.group(2).strip(" -").lower() in _MISHEARD_BY or bool(re.match("[दड]ीपी", m.group(0)))))
        else:
            n = float(m.group(1))
            out.append(Mention(n if field == "temperature" else int(n), m.start(), m.end()))
    if field == "blood_pressure" and not out and re.search(_LABELS[field], text, re.I):
        # "BP is 188 128 over 76": the label and the value are there, with something else between them
        pairs = [m for m in re.finditer(_BP_VALUE, text, re.I) if int(m.group(1)) > int(m.group(3))]
        out = [Mention(f"{m.group(1)}/{m.group(3)}", m.start(), m.end(), doubtful=True) for m in pairs]
        if not out:
            # "BP 118 74": no "by" between the two numbers
            m = re.search(_LABELS[field] + _IS + r"(\d{2,3})[\s,.-]+(\d{2,3})(?!\d|\s*-?\s*(?:year|yr|old|வய|साल))", text, re.I)
            if m and 60 <= int(m.group(1)) <= 260 and 30 <= int(m.group(2)) <= int(m.group(1)) - 15:
                out = [Mention(f"{m.group(1)}/{m.group(2)}", m.start(), m.end(), doubtful=True)]
    if field == "blood_pressure" and not out:
        # "vitals 160 95": two numbers side by side with no name. Only blood pressure is said like that.
        m = re.search(r"(?:\bvitals?\b|வாட்ஸ்|வைட்டல்\S*|वाइटि?ल\S*)\D{0,12}?(\d{2,3})\s+(\d{2,3})(?!\d)", text, re.I)
        if m and 70 <= int(m.group(1)) <= 260 and 40 <= int(m.group(2)) <= int(m.group(1)) - 15:
            out = [Mention(f"{m.group(1)}/{m.group(2)}", m.start(), m.end(), doubtful=True)]
    if out and field != "temperature":
        out += _repeated_after(field, text, out[-1].end)
    return out


def _repeated_after(field: str, text: str, end: int) -> list[Mention]:
    """"BP 100 by 70, sorry, 90 by 60": the corrected value comes without its label."""
    value = _BP_VALUE if field == "blood_pressure" else r"(\d{1,3})(?![\d/]|\s*(?:by|over|bata)\b)"
    filler = r"(?:[\s,.;:—–-]*\b(?:oh|uh+|um+|ah+|er+|hmm+|ok(?:ay)?|no|wait|so|i'?m|very|arre|aiyo)\b)*"
    cue = rf"(?:{filler}[\s,.;:—–-]*(?:{_CORRECTION.pattern}))+{filler}"  # "sorry", "nahi nahi", "oh sorry"
    m = re.match(cue + r"[\s,.;:—–-]*(?:(?:it\s+(?:is|was)|it'?s|is|make\s+(?:that|it)|that\s+is|that'?s)\s+)?" + value, text[end:], re.I)
    if not m:
        return []
    shown = f"{m.group(1)}/{m.group(3)}" if field == "blood_pressure" else int(m.group(1))
    return [Mention(shown, end + m.start(1), end + m.end())]


def _taken_back(field: str, text: str, end: int) -> Optional[list[Any]]:
    """A correction that could not be read with certainty: "pulse 110 per minute ... sorry, that should be 118".
    Returns the other values to offer, or None when nothing was taken back."""
    m = re.match(rf"[^\d]{{0,30}}?{_TAKES_BACK}([^\d]{{0,30}}?)(?<![A-Za-z])(\d{{1,3}})(?!\d)", text[end:], re.I)
    if not m or any(re.search(label, m.group(1), re.I) for label in _LABELS.values()):
        return None
    if field == "blood_pressure":
        pair = re.match(_BP_VALUE, text[end + m.start(2):], re.I)
        return [f"{pair.group(1)}/{pair.group(3)}"] if pair else []
    number = int(m.group(2))
    if _belongs_elsewhere(field, number, text):
        return None
    lo, hi = RANGES.get(field, (0, 999))
    return [number] if lo <= number <= hi else []


def _number_right_after(field: str, text: str, end: int) -> Optional[int]:
    """"పల్స్ 123 సీ 142": a second reading one short word after the first is probably a "sorry" the speech model
    misheard. Neither number may be shown as certain. Returns the second number, or None."""
    if field == "blood_pressure":
        return None
    m = re.match(r"[\s,.;:]+([^\s\d,.;:]{1,4})[\s,.;:]+(\d{1,3})(?![\d/.])", text[end:])
    if not m or any(re.fullmatch(label, m.group(1), re.I) or re.match(label, text[end + m.start(1):], re.I) for label in _LABELS.values()):
        return None
    if UNITS_AFTER.match(text[end + m.end():]) or re.match(r"\s*(?:min|hour|year|నిమిష|గంట|సంవత్స|ఏళ్|मिन|घंट|साल|நிமி|மணி|வய)", text[end + m.end():], re.I):
        return None
    number = int(m.group(2))
    lo, hi = RANGES.get(field, (0, 999))
    if not lo <= number <= hi or _belongs_elsewhere(field, number, text):
        return None
    return number


def _clean_bp(value: Any) -> Optional[str]:
    m = re.search(r"(\d{2,3})\D+(\d{2,3})", str(value)) if value is not None else None
    return f"{m.group(1)}/{m.group(2)}" if m else None


def _in_transcript(field: str, value: Any, text: str) -> bool:
    if field == "blood_pressure":
        s, d = value.split("/")
        return bool(re.search(rf"(?<!\d){s}(?!\s+{d})\D{{1,12}}{d}(?!\d)", text))
    return bool(re.search(rf"(?<![\d.]){value:g}(?![\d]|\.\d)", text))


def _check_range(field: str, r: FieldResult) -> FieldResult:
    if r.status is not FieldStatus.EXTRACTED or r.value is None:
        return r
    if field == "blood_pressure":
        s, d = map(int, r.value.split("/"))
        bad = not (40 <= s <= 300 and 20 <= d <= 200 and s > d)
    else:
        lo, hi = RANGES[field]
        bad = not lo <= r.value <= hi
    if bad:
        r.status, r.reason = FieldStatus.UNCERTAIN, "Unusual value. Please confirm."
    return r


def _belongs_elsewhere(field: str, value: Any, text: str) -> bool:
    for other in (*_LABELS, "age", "eta_minutes"):
        if other != field:
            for m in _mentions(other, text):
                if value in ([int(x) for x in m.value.split("/")] if isinstance(m.value, str) else [m.value]):
                    return True
    return False


def _misheard_number(field: str, text: str) -> Optional[tuple[str, list[int]]]:
    """"SpO2 बनावे": the label is clear and the next word is almost a number (बानवे, 92)."""
    label = _LABELS.get(field)
    if not label or field == "blood_pressure":
        return None
    for m in re.finditer(label + r"\s+(\S+)", text, re.I):
        word = m.groups()[-1].strip(".,;:।")
        number = sounds_like(word)
        if number is not None:
            # "पल्स बनावे सारी सारी आतन्वे": both the first value and the correction were misheard
            after = re.match(rf"(?:[\s,.;:—–-]*(?:{_TAKES_BACK}))+[\s,.;:—–-]*(\S+)", text[m.end():], re.I)
            if not after:
                return word, [number]
            new = after.group(1).strip(".,;:।")
            later = int(new) if new.isdigit() else sounds_like(new)
            # An unread correction must never leave the old value as the only choice
            return f"{word} ... {new}", [later, number] if later else []
    return None


def check_number(field: str, model_value: Any, text: str) -> FieldResult:
    """`text` is the transcript with number words already turned into digits."""
    if field == "blood_pressure":
        model_value = _clean_bp(model_value)
    elif model_value is not None:
        try:
            model_value = float(model_value) if field == "temperature" else int(round(float(model_value)))
        except (TypeError, ValueError):
            model_value = None
    U, E = FieldStatus.UNCERTAIN, FieldStatus.EXTRACTED
    said = _mentions(field, text)
    distinct = list(dict.fromkeys(m.value for m in said))
    # On GH_TEST_005 Llama moved every reading one field along (pulse 104, breathing 86, SpO2 102, sugar 94).
    # A number spoken with another field's name is that field's number, so it is no candidate here.
    if model_value is not None and model_value not in distinct and field != "blood_pressure" and _belongs_elsewhere(field, model_value, text):
        model_value = None

    if len(distinct) > 1:
        all_corrected = all(_CORRECTION.search(text[a.start:b.start]) for a, b in zip(said, said[1:]) if a.value != b.value)
        if not all_corrected:
            return FieldResult(status=FieldStatus.CONFLICTING, alternatives=distinct,
                               reason="Different values were spoken. Please confirm which is right.")
        final = said[-1].value
        earlier = [v for v in distinct if v != final]
        return _check_range(field, FieldResult(value=final, status=E, corrected_from=earlier,
                                               reason="The speaker corrected this value."))
    if distinct:
        heard = distinct[0]
        other = _taken_back(field, text, said[-1].end)
        if other is not None and heard not in other:
            return FieldResult(status=FieldStatus.CONFLICTING, alternatives=[*other, heard],
                               reason="This may have been corrected while speaking. Please listen and confirm.")
        before = re.search(r"(?<![\d/.])(\d{1,3})[\s,.-]+$", text[:said[0].start]) if field == "age" and len(said) == 1 else None
        if before and int(before.group(1)) != heard and 1 <= int(before.group(1)) <= 120 and not _belongs_elsewhere(field, int(before.group(1)), text):
            # "sixty one sixty nine year old": the speaker started again, and either number could be the age
            return FieldResult(status=FieldStatus.CONFLICTING, alternatives=[heard, int(before.group(1))],
                               reason="Two ages were said one after the other. Please confirm.")
        later = _number_right_after(field, text, said[-1].end) if other is None else None
        if later is not None and later != heard:
            return FieldResult(status=FieldStatus.CONFLICTING, alternatives=[later, heard],
                               reason="Another number was said right after this one. It may be a correction. Please confirm.")
        if said[0].doubtful:
            return FieldResult(value=heard, status=U, reason="The words around this value were not clear. Please confirm.")
        if model_value is None:
            return FieldResult(value=heard, status=U, reason="Found in the transcript but the model missed it. Please confirm.")
        if model_value != heard:
            if _in_transcript(field, model_value, text):
                return FieldResult(status=U, alternatives=[heard, model_value], reason="The transcript and the model disagree. Please confirm.")
            return FieldResult(value=heard, status=U, reason=f"The AI wrote {model_value}, which was not heard. Please confirm.")
        return _check_range(field, FieldResult(value=heard, status=E))
    guess = _misheard_number(field, text)
    if guess:
        if not guess[1]:
            return FieldResult(status=U, reason=f'Heard "{guess[0]}": this was corrected, but the new number was not understood. Please enter it.')
        return FieldResult(status=U, alternatives=guess[1], reason=f'Heard as "{guess[0]}", which may mean {" or ".join(map(str, guess[1]))}. Please confirm.')
    if model_value is None:
        # "blood pressure tablets" and "शुगर की मरीज" name an illness or a medicine, not a reading
        if re.search(_LABELS.get(field, r"(?!)") + r"(?!\s*(?:tablet|medic|problem|patient|ki\b|ka\b|की|का|के|இருக்|பேஷ|நோய்|மாத்திர))", text, re.I):
            # "ரெஸ்பிரேட்டரி ரேட் நடத்தும்போது": the reading was given, but the number was misheard as a word
            return FieldResult(status=U, reason="This was mentioned, but the number was not understood. Please enter it.")
        return FieldResult()
    if _in_transcript(field, model_value, text):
        return FieldResult(status=U, alternatives=[model_value], reason="The number was spoken, but not clearly for this field. Please confirm.")
    return FieldResult(status=U, alternatives=[model_value], alternatives_heard=False,
                           reason="This number is not in the transcript. Please confirm.")


def _check_sex(value: Optional[str], text: str) -> FieldResult:
    unclear = re.search(r"(?<![\u0B80-\u0BFF])(?:மெயில்|மேல்|ஃ?பி?[பீெ]\S{0,2}மே?ய?ி?ல்)(?=\s)", text)
    if unclear and not any(re.search(p, text, re.I) for p in _SEX.values()):
        # The Tamil model writes both "male" and "female" as மெயில்
        return FieldResult(status=FieldStatus.UNCERTAIN, alternatives=["female", "male"],
                           reason=f'Heard "{unclear.group(0)}", which can be male or female. Please choose.')
    said = [s for s, p in _SEX.items() if re.search(p, text, re.I)]
    strong = [s for s in said if re.search(rf"\b{s}\b", text, re.I)]
    said = strong or said
    if len(said) > 1:
        return FieldResult(status=FieldStatus.CONFLICTING, alternatives=said, reason="Both male and female words were spoken.")
    if not said:
        return FieldResult() if value is None else FieldResult(
            status=FieldStatus.UNCERTAIN, alternatives=[value], alternatives_heard=False,
                           reason="Not stated in the transcript. Please confirm.")
    if value in (None, said[0]):
        return FieldResult(value=said[0], status=FieldStatus.EXTRACTED)
    return FieldResult(value=said[0], status=FieldStatus.UNCERTAIN, reason=f"The AI wrote {value}, which was not heard. Please confirm.")


_TIME_WORDS = re.compile(
    r"\b(?:min\w*|hours?|hrs?|days?|weeks?|morning|evening|afternoon|night|noon|today|yesterday|ago|since|subah|shaam|raat|kal|aaj|"
    r"ghant\w*|din|pehle|kaal\w*|nethu|nettu|munn\w*)\b|मिन|घंट|दिन|सुबह|शाम|रात|कल|आज|पहले|நிமி|மணி|நாள்|காலை|மாலை|நேத்து|முன்ன|నిమిష|గంట|రోజు|క్రితం|నిన్న", re.I)


_AGO = r"(min\S*|मिन\S*|நிமி\S*|மின[ிு]ட்\S*|nimi\S*|hours?|hrs?|ghante?|घंटे?|மணி\s*நேர\S*|నిమిష\S*|గంట\S*)\s*(?:ago|back|before|earlier|pehle|पहले|पेले|से(?!\s*पहले)|munn\S*|முன்\S*|క్రి\S*|ముందు)"


def _onset_from_rules(text: str) -> tuple[SymptomOnset, FieldResult]:
    """The model missed the start time, but "32 நிமிஷமா முன்னாடி" was said."""
    m = re.search(r"(\d{1,3})\s*" + _AGO, text, re.I) or re.search(r"\b(?:for|since)\s+(?:the\s+)?(?:past|last)?\s*(\d{1,3})\s*(min\w*|hours?|hrs?)\b", text, re.I)
    if m:
        hours = re.match(r"hour|hr|ghant|घंट|மணி|గంట", m.group(2), re.I)
        minutes = int(m.group(1)) * (60 if hours else 1)
        stated = f"{m.group(1)} {'hours' if hours else 'minutes'} ago"
        return SymptomOnset(as_stated=stated, minutes_ago=minutes, approximate=True), FieldResult(
            value=stated, status=FieldStatus.UNCERTAIN, reason="Found in the transcript but the model missed it. Please confirm.")
    m = re.search(r"(\S+)\s+" + _AGO, text, re.I)
    number = sounds_like(m.group(1)) if m else None
    if number:
        return SymptomOnset(), FieldResult(status=FieldStatus.UNCERTAIN, alternatives=[f"{number} minutes ago"],
                                           reason=f'Heard as "{m.group(1)}", which may mean {number}. Please confirm.')
    return SymptomOnset(), FieldResult()


# Things said in Hindi or Tamil that Llama often misses: what was said -> (field, English words)
_HEARD = (
    (r"सा[ंँ]?स\s*ले\S*\s*(?:में|मे)?\s*\S*\s*त\S*क\S*|மூச்சு\s*\S*\s*(?:கஷ்ட|திணற|சிரம)", "chief_complaint", "difficulty breathing"),
    (r"(?:सीने|छाती)\s*(?:में|मे)\s*\S*\s*दर्द|நெஞ்சு\s*வலி", "chief_complaint", "chest pain"),
    (r"आस्मा|अस्थमा|आसमा|दमा|ஆஸ்துமா", "medical_history", "asthma"),
    (r"डा[इय]ब\S*|मधुमेह|டயாபடி\S*|டையபே\S*|டியபெடி\S*|டையைபேடி\S*", "medical_history", "diabetes"),
    # What was said, not what it implies: insulin is not turned into "diabetes"
    (r"இன்சுல\S*|இன்சில\S*|इंसुलिन|इन्सुलिन", "medical_history", "on insulin"),
    (r"மயக்க\S*|மாய்?க்க\S*|चक्कर", "symptoms", "fainting or dizziness"),
    (r"ஸ்வெட்டிங்|स्वेटिंग", "symptoms", "sweating"),
    (r"दिल\s*का\s*दौरा|हार्ट\s*अटैक|ஹார்ட்\s*அட்டாக்\S*|மாரடைப்பு", "chief_complaint", "heart attack"),
    (r"(?:बाइक|बाईक|मोटरसाइकिल)\s*\S*\s*(?:एक्सी\S*|दुर्घटना)", "chief_complaint", "bike accident"),
    (r"एक्सीड\S*|एक्सिड\S*|दुर्घटना|ஆக்[ஸச]ி\S*டென்\S*|விபத்து", "chief_complaint", "accident"),
    (r"(?:सी[ढध]\S*)\s*से\s*गिर\S*|படிக்கட்\S*\s*(?:\S+\s+){0,2}?விழுந்\S*", "chief_complaint", "fall down the stairs"),
    (r"गिर\s*(?:गय\S*|गए|गई|पड़\S*)|விழுந்து\S*", "chief_complaint", "fall"),
    (r"शुगर\s*(?:की|का|के)?\s*(?:मरीज|पेशेंट|बीमारी|प्रॉब्लम)|சுகர்\s*(?:இருக்\S*|பேஷ\S*)|சர்க்கரை\s*(?:நோய்|வியாதி)\S*", "medical_history", "diabetes"),
    (r"(?:बीपी|ब्लड\s*प्रेशर)\s*(?:की|का)\s*(?:मरीज|पेशेंट|बीमारी)|பி\s*பி\s*பேஷ\S*", "medical_history", "high blood pressure"),
    (r"(?:बीपी|ब्लड\s*प्रेशर)\s*(?:की|का)\s*(?:दवा\S*|गोली)|பி\s*பி\s*மாத்திர\S*", "medical_history", "takes blood pressure medicine"),
    (r"पट्टी|बैंडेज|\bbandage|பே[ண்ன]+டே\S*|கட்டு\s*போட்\S*", "interventions", "bandage"),
    (r"पेन\s*किलर|दर्द\s*की\s*(?:दवा\S*|गोली)", "interventions", "painkiller"),
    (r"स्प्लिंट|स्प्लिन्ट", "interventions", "splint"),
    (r"பைக்\s*ஆக்\S*", "chief_complaint", "bike accident"),
    (r"(?:வலி|வழி)யில\s*இருக்\S*", "symptoms", "in pain"),  # வழி (way) is how the model wrote வலி (pain)
    (r"முழ[ிு]ச்\S*|முடிச்சு\s*தான்\s*இருக்\S*", "vitals.consciousness", "awake"),
    (r"பேசிட்டு\s*(?:தான்\s*)?இருக்\S*|बात\s*कर\s*(?:रहे|रहा|रही)", "vitals.consciousness", "talking"),
    (r"ஸ்பிரின்ட்|ஸ்ப்?ிளின்ட்|ஸ்ப்ளின்ட்", "interventions", "splint"),
    (r"(?:பெண்கள்|பெய[னி]\S*\s*கி[லள]\S*|பெயின்கி\S*)\s*(?:கொடு|குடு)\S*", "interventions", "painkiller"),
    (r"செட்டிங்\S*", "symptoms", "sweating"),  # how every model wrote Guru's "sweating"
    (r"கன்[ஃ]?[பி]\S*யூஸ்\S*|கன்பியுஸ்\S*|குழப்ப\S*|उलझन", "vitals.consciousness", "confused"),
    (r"(?:होश|खोश|वोश|hosh)\s*(?:में|मे|mein)|சுயநினை\S*", "vitals.consciousness", "alert"),
    (r"(?:பென்சிலின்|பெனிசிலின்|பெண்சிலின்|पेनिसिलिन)\s*(?:அலர்ஜி|அல்லர்ஜி|एलर्जी|अलर्जी)", "allergies", "penicillin"),
    (r"(?:ऑक्स\S*|ओक्स\S*|अवक्स\S*)\s*(?:लगा\S*|दिया|दी|शुरू)|ஆக்[ஸச]ி\S*\s*(?:கொடு\S*|குடு\S*|போட்\S*)", "interventions", "oxygen"),
    (r"(?:ஐ\s*வி|அய்வி)\s*(?:லைன்)?\s*போட்\S*|आई\s*वी\s*लाइन", "interventions", "IV line"),
)
_NOT = re.compile(r"नहीं|nahi|இல்ல|illa|கிடையாது", re.I)


# Injuries and signs in Hindi and Tamil: what was said -> English. With True, the body part beside it is added.
_HEARD_FINDINGS = (
    (r"(?:टूट|तूट|फ्रै?क्चर)\S*|உடைஞ்\S*|உடைந்\S*|ஒடஞ்\S*|எலும்பு\s*முறி\S*|(?:ஃ?பி?ராக்சர்|பிராக்ச\S*)", "broken bone", True),
    (r"चोट|घाव|காயம்\S*|அடி\s*(?:பட்\S*)?(?=[\s,.]|$)", "injury", True),
    (r"(?:खून|ब्लड)\s*(?:बह|निकल|आ)\S*|ब्लीडिंग|(?:ரத்தம்|இரத்தம்)\s*(?:வரு|வந்|போ|கொட்)\S*|பி?ளீடிங்", "bleeding", True),
    (r"उल्टी\S*|वोमिट\S*|வாந்தி\S*|வாமிட்\S*", "vomiting", False),
    (r"(?<!दिल का )दौरा|दौरे|मिर्गी|வலிப்பு\S*|ஃ?பிட்ஸ்", "seizure", False),
    (r"बुखार|காய்ச்சல்\S*", "fever", False),
    (r"लकवा|பக்கவாத\S*", "paralysis", False),
    (r"पसीन\S*|வேர்க்\S*|வேர்த்\S*|வியர்\S*", "sweating", False),
    (r"बेहोश\S*", "fainted or unconscious", False),
    (r"(?:पेट)\s*(?:में|मे)\s*\S*\s*दर्द|வயி\S*\s*வலி\S*", "abdominal pain", False),
    (r"सिर\s*(?:में|मे)?\s*\S*\s*दर्द|தலை\s*வலி\S*", "headache", False),
)
_BODY = (("leg", r"पैर|टांग|கால்"), ("arm", r"हाथ|बाजू|आर्म|आम(?=\s)|ஆர்ம்|கை(?=\S{0,3}\s)"), ("head", r"सिर|सर\s*(?:पर|में)|தலை"), ("chest", r"सीने|छाती|நெஞ்சு"),
         ("back", r"पीठ|कमर|முதுகு"), ("hip", r"कूल्हे|இடுப்பு"), ("neck", r"गर्दन|கழுத்து"))
_SIDE = (("left", r"बाय[ांं]+|बाएं|बाएँ|लेफ्ट|இடது|லெஃ?ப்ட்"), ("right", r"दाय[ांं]+|दाएं|दाएँ|दाहिन|राइट|வலது|ரைட்"))


def _add_heard_findings(f: dict[str, FieldResult], model: dict[str, Any], transcript: str) -> None:
    """Llama misses most injuries in Hindi and Tamil. Offer them; nothing is filled in without a tap."""
    kept = " ".join(x for n in ("symptoms", "chief_complaint", "medical_history") for x in _texts(model.get(n))).lower()
    found: list[str] = []
    for said, english, with_part in _HEARD_FINDINGS:
        for m in re.finditer(said, transcript):
            if _NOT.search(re.split(r"[.,;।]", transcript[m.end():m.end() + 14])[0]):
                continue
            label = english
            if with_part:
                part_of = re.split(r"[.,;।]", transcript[max(0, m.start() - 35):m.start()])[-1] + " "
                where = [next((n for n, p in group if re.search(p, part_of)), "") for group in (_SIDE, _BODY)]
                label = f"{english}: {' '.join(w for w in where if w)}" if any(where) else english
            if english.split()[0][:5] not in kept and label not in found:
                found.append(label)
    r = f["symptoms"]
    have = " ".join(map(str, [*(r.value or []), *(r.alternatives if r.alternatives_heard else [])])).lower()
    found = [x for x in found if x.split(":")[0].lower() not in have and not (x == "sweating" and "sweat" in have)]
    if not found:
        return
    guessed = "" if r.alternatives_heard or not r.alternatives else f" The AI guessed something else, unheard: {', '.join(map(str, r.alternatives))}."
    f["symptoms"] = FieldResult(value=r.value, status=FieldStatus.UNCERTAIN, alternatives=[*(r.alternatives if r.alternatives_heard else []), *found],
                                reason="This was heard. Please confirm." + guessed)


_AWAKE = r"alert|conscious|awake|orient\w*|respon\w*"
_NOT_AWAKE = (
    (rf"\b(?:not|isn'?t|wasn'?t|no\s+longer|never|barely|hardly)\s+(?:\w+\s+){{0,2}}?({_AWAKE})\b[^.,;]{{0,20}}", None),
    (r"\bunconscious\b", "unconscious"), (r"\bunresponsive\b", "unresponsive"),
    (r"होश\s*(?:में|मे)?\s*(?:भी\s*)?(?:नहीं|नही)|\bhosh\s*(?:mein|me|main)?\s*nahi+n?|बेहोश\S*|\bbehosh|சுயநினை\S*\s*(?:இல்ல|illa)\S*|\bsuyaninaivu\s*illa\w*", "not conscious"),
)


def _check_not_awake(f: dict[str, FieldResult], transcript: str) -> None:
    """"Not conscious" must never be shown as "alert" because the model dropped the "not"."""
    r = f["vitals.consciousness"]
    claims = [str(x) for x in (r.value, *r.alternatives) if x]
    awake = [c for c in claims if re.search(rf"\b(?:{_AWAKE})\b", c, re.I) and not re.search(r"\b(?:not|no|un\w+)\b", c, re.I)]
    for pattern, english in _NOT_AWAKE:
        m = re.search(pattern, transcript, re.I)
        if not m:
            continue
        if english is None and not any(m.group(1).lower()[:5] in c.lower() for c in claims) and claims:
            continue  # "alert but not oriented"
        said = english or m.group(0).strip()
        if claims and not awake and r.status is not FieldStatus.MISSING:
            return
        f["vitals.consciousness"] = FieldResult(
            status=FieldStatus.CONFLICTING if awake else FieldStatus.UNCERTAIN, alternatives=[said, *(awake if not english is None and r.alternatives_heard else [])],
            reason=f'Heard "{m.group(0).strip()}". Please confirm.' + (f" The AI wrote: {awake[0]}." if awake else ""))
        return


def _add_heard(f: dict[str, FieldResult], transcript: str) -> None:
    """Offer what was clearly said, to be confirmed. Never replaces a value that has support."""
    for pattern, name, english in _HEARD:
        m = re.search(pattern, transcript, re.I)
        if not m or _NOT.search(transcript[m.end():m.end() + 12]) or (name == "interventions" and denies_giving(m.group(0))):
            continue
        r = f[name]
        have = " ".join(map(str, r.value)) if isinstance(r.value, list) else str(r.value or "")
        if english.split()[-1][:6] in have.lower() or (name == "chief_complaint" and r.value):
            continue
        if name == "vitals.consciousness" and r.value:  # never let "alert" stand when "confused" was said
            f[name] = FieldResult(status=FieldStatus.CONFLICTING, alternatives=[r.value, english],
                                  reason=f'Also heard "{m.group(0).strip()}". Please confirm which is right.')
            continue
        guessed = "" if r.alternatives_heard or not r.alternatives else f" The AI guessed something else, unheard: {', '.join(map(str, r.alternatives))}."
        options = list(r.alternatives) if r.alternatives_heard else []
        if any(english in str(o) for o in options):  # "bike accident" already says "accident"
            continue
        f[name] = FieldResult(value=r.value, status=FieldStatus.UNCERTAIN, alternatives=[*options, english],
                              reason=(r.reason if r.alternatives_heard and r.alternatives else f'Heard "{m.group(0).strip()}". Please confirm.') + guessed)


def _check_onset(stated: Optional[str], text: str) -> tuple[SymptomOnset, FieldResult]:
    """`stated` must be a time that was spoken, and must not be the arrival time."""
    if not stated or not _TIME_WORDS.search(stated):
        return _onset_from_rules(text)
    arrival = [(m.start, m.end) for m in _mentions("eta_minutes", text)]
    spoken = [m for m in _ONSET.finditer(text) if not any(a < m.end() and m.start() < b for a, b in arrival)]
    digits = convert_numbers(stated)[0]
    m = _ONSET.search(digits)
    if not m:
        onset = SymptomOnset(as_stated=stated, approximate=True)
        if re.search(r"\d", digits) or _unsupported([stated], text):
            return SymptomOnset(), FieldResult(status=FieldStatus.UNCERTAIN, alternatives=[stated],
                                               alternatives_heard=False,
                           reason="This time is not in the transcript. Please confirm.")
        return onset, FieldResult(value=stated, status=FieldStatus.EXTRACTED)
    match = next((x for x in spoken if x.group(1) == m.group(1)), None)
    if not match:
        onset, heard = _onset_from_rules(text)
        if heard.status is not FieldStatus.MISSING:
            heard.reason = f"{heard.reason} The AI guessed something else, unheard: {stated}."
            return onset, heard
        return SymptomOnset(), FieldResult(status=FieldStatus.UNCERTAIN, alternatives=[stated], alternatives_heard=False,
                                           reason="This start time was not spoken. Please confirm.")
    hours = re.match(r"hour|hr|ghant|घंट|மணி|mani|గంట", match.group(2), re.I)
    other = _taken_back("symptom_onset", text, match.end())
    if other:
        return SymptomOnset(), FieldResult(status=FieldStatus.CONFLICTING, alternatives=[f"{other[0]} {'hours' if hours else 'minutes'} ago", stated],
                                           reason="This may have been corrected while speaking. Please listen and confirm.")
    near = text[max(0, match.start() - 25):match.start()]
    onset = SymptomOnset(as_stated=stated, minutes_ago=int(match.group(1)) * (60 if hours else 1),
                         approximate=bool(_APPROX.search(stated) or _APPROX.search(near)))
    return onset, FieldResult(value=stated, status=FieldStatus.EXTRACTED)


_STOP = set("the and with for was has given started on in of to a an is he she patient left right no not known some line "
            "therapy severe sudden feeling history pain high low".split())
# English words the model may write -> what is actually said in Hindi / Tamil. Anything else that has no
# match in the transcript is treated as possibly invented.
_SAME_MEANING = {
    r"breath|dyspn": r"sa+ns|moochu|mochu|सांस|साँस|सास|மூச்சு", r"chest": r"seen[ea]|chh?a+ti|nenju|सीन|छाती|நெஞ்சு|மார்பு",
    r"asthma": r"asma|आस्मा|अस्थमा|आसमा|दमा|ஆஸ்துமா", r"diabet": r"sugar\s*(?:ki|ka|patient)|madhumeh|डा[इय]ब|मधुमेह|டயாபடி|டையபே|சர்க்கரை\s*நோய்",
    r"sweat": r"pasee?na|vervai|viyarvai|पसीन|வியர்வை|வேர்வை", r"faint|unconscious|collapse|dizz": r"behosh|chakkar|mayakk?am|बेहोश|चक्कर|மயக்க|மாயக்க",
    r"fever": r"bukha+r|kaa?ichal|बुखार|காய்ச்சல்", r"vomit": r"ulti|vaanthi|उल्टी|வாந்தி", r"bleed|blood loss": r"khoo?n|ra(?:th|tt)am|खून|ரத்தம்",
    r"fractur|broken": r"हड्डी|haddi|elumbu|எலும்பு|टूट|तूट|फ्रै?क्चर|உடைஞ்|உடைந்|ஒடஞ்", r"seiz|convuls": r"दौरा|दौरे|मिर्गी|வலிப்பு",
    r"injur|wound": r"चोट|घाव|காயம்|அடி", r"weak|paraly|not moving|unable to move|stopped work": r"kamzor|kaam\s*karna\s*band|lakwa|velai\s*seiyal|कमज़ोर|लकवा|பலவீன",
    r"slur|speech": r"awaa?z\s*ladkhad|bol\s*nahi|kulari?|आवाज़?\s*लड़|குளற", r"alert|conscious|awake": r"hosh\s*mein|होश\s*में|खोश|वोश|बात\s*कर|பேசி?ட்டு|முழ[ிு]ச்|முடிச்சு\s*தான்|சுயநினை",
    r"confus": r"uljhan|kuzhapp?am|उलझन|குழப்ப|கன்பி", r"accident|crash|collision": r"durghatna|vibathu|दुर्घटना|एक्सीडेंट|விபத்து",
    r"nebuli": r"नेब|நெபு", r"oxygen|\bo2\b|oxigen": r"ऑक्स|ओक्स|अक्स|अवक्स|ஆக்[ஸச]ி", r"dextrose|glucose": r"டெக்ஸ்|தேக்ஷ்|டெக்ஷ்|डेक्स", r"saline": r"सलाइन|சலைன்",
    r"aspirin": r"एस्पिरिन|ஆஸ்பிரின்", r"penicillin": r"पेनिसिलिन|பெ(?:ன்|னி)சிலின்|பென்சிலின்|பெண்சிலின்", r"headache|head": r"sir\s*(?:dard|par)|thala|सिर|தலை",
    r"abdom|stomach": r"pet\b|vayiru|पेट|வயிறு|வயிற்ற", r"\biv\b|cannula": r"आई\s*वी|ஐ\s*வி|அய்வி|IV",
}


_NATIVE_WORD = re.compile(r"[\u0900-\u097F]+|[\u0B80-\u0BFF]+")


def _unsupported(items: list[str], text: str) -> list[str]:
    """Items with nothing behind them in the transcript, or with a number (a dose) that was not spoken."""
    low = text.lower()
    heard_words = {_fold(w) for w in _NATIVE_WORD.findall(text)}
    spoken_numbers = set(re.findall(r"\d+(?:\.\d+)?", f"{low} {convert_numbers(text)[0]}"))  # "two IV lines" = "2 IV lines"
    out = []
    for item in items:
        english = item.lower()
        if not re.search(r"\b(?:no|not|without|denies)\b", english):
            # "no chest pain" must not come back as the symptom "chest pain"
            seen = [m for w in re.findall(r"[a-z]{4,}", english) if w not in _STOP for m in re.finditer(rf"(?<![a-z]){re.escape(w[:5])}", low)]
            if seen and all(re.search(r"\b(?:no|denies|without|never\s+had)\s+(?:\w+\s+){0,3}$", low[:m.start()]) for m in seen):
                out.append(item)
                continue
        if "fluid" in english and not re.search(r"fluid|saline|drip|सलाइन|ड्रिप|சலைன்|ட்ரிப்", text, re.I):
            out.append(item)  # an IV line is not the same as IV fluids
            continue
        native = [_fold(w) for w in _NATIVE_WORD.findall(item)]
        if native:
            # Hindi / Tamil answer: every word must have been spoken. Llama once answered a garbled Tamil
            # transcript with an invented headache, operation and milk allergy.
            if not all(any(h.startswith(w[:4]) for h in heard_words) for w in native if len(w) > 1):
                out.append(item)
            continue
        if any(n not in spoken_numbers for n in re.findall(r"\d+(?:\.\d+)?", english)):
            out.append(item)
            continue
        words = [w for w in re.findall(r"[a-z]{3,}", english) if w not in _STOP and w not in ("mg", "ml", "milligrams", "minutes")]
        if not words and not any(re.search(e, english) for e in _SAME_MEANING):
            words = re.findall(r"[a-z]{3,}", english)
        heard = any(re.search(rf"(?<![a-z]){re.escape(w[:5])}", low) for w in words)
        same = any(re.search(e, english) and re.search(said, text, re.I) for e, said in _SAME_MEANING.items())
        if not heard and not same and re.search(r"[a-z]{2,}", english):
            out.append(item)
    return out


_DOUBT = r"(?:possible|possibly|suspected|suspect|probable|probably|query|likely|maybe|may\s+be|might\s+be|looks?\s+like|lag\s+raha|shayad|शायद)"


def _keep_doubt(value: str, text: str) -> str:
    """"possible stroke" must never become "stroke"."""
    if re.search(rf"\b{_DOUBT}\b", value, re.I):
        return value
    for w in re.findall(r"[A-Za-z]{4,}", value):
        if w.lower() not in _STOP and re.search(rf"\b{_DOUBT}\W+(?:\w+\W+){{0,2}}{re.escape(w)}|\b{re.escape(w)}\W+(?:\w+\W+)?(?:lag\s+raha|shayad)\b", text, re.I):
            said = re.search(rf"\b(suspected|probable|likely)\W+(?:\w+\W+){{0,2}}{re.escape(w)}", text, re.I)
            return f"{said.group(1).lower() if said else 'possible'} {value}"
    return value


_NOTHING = {"none", "null", "unknown", "n/a", "na", "nil", "not stated", "not mentioned", "not known", "not specified"}


def _texts(value: Any) -> list[str]:
    items = [value] if isinstance(value, str) else (value or [])
    return list(dict.fromkeys(str(i).strip() for i in items if i and str(i).strip()))


# Treatments worth finding even when the model misses them. Oxygen is left out: "oxygen level" is not a treatment.
_TREATMENT_WORDS = {"nebulizer": r"nebuli|नेब|நெபு", "dextrose": r"dextrose|डेक्स|டெக்ஸ்|டெக்ஷ்|தேக்ஷ்|டேக்ஷ்",
                    "saline": r"\bsaline|सलाइन|சலைன்", "aspirin": r"aspirin|एस्पिरिन|ஆஸ்பிரின்", "splint": r"\bsplint", "bandage": r"\bbandag",
                    "tourniquet": r"tourniquet", "neck collar": r"\bcollar\b", "CPR": r"\bcpr\b|chest compressions"}


def _check_missed_treatment(f: dict[str, FieldResult], captured: list[str], transcript: str) -> None:
    have = " ".join(captured)
    missed = [name for name, words in _TREATMENT_WORDS.items()
              if re.search(words, transcript, re.I) and not re.search(words, have, re.I)]
    if missed:
        r = f["interventions"]
        guessed = "" if r.alternatives_heard or not r.alternatives else f" The AI also guessed, unheard: {', '.join(map(str, r.alternatives))}."
        f["interventions"] = FieldResult(value=r.value, status=FieldStatus.UNCERTAIN, alternatives=missed,
                                         reason="A treatment was mentioned but not fully captured. Please confirm." + guessed)


# Injuries and warning signs worth finding even when the model misses them: what was said -> stems that show it was kept
_FINDINGS = (
    (r"\b(?:broken|broke|fractur\w*)\b", r"brok|fractur"), (r"\b(?:cut|cuts|lacerat\w*|gash|wounds?)\b", r"\bcuts?\b|lacerat|gash|wound"),
    (r"\b(?:bleeding|blood\s+loss)\b", r"bleed|blood loss"), (r"\b(?:burns|burnt|burned)\b", r"burn"), (r"\b(?:dislocat\w*)\b", r"dislocat"),
    (r"\b(?:swelling|swollen|deform\w*)\b", r"swell|swoll|deform"), (r"\bsweat\w*\b", r"sweat|diaphor"), (r"\bvomit\w*\b", r"vomit"),
    (r"\b(?:seizures?|convuls\w*|fits)\b", r"seiz|convuls|fits"), (r"\b(?:unconscious|unresponsive|collapsed|fainted|passed\s+out)\b", r"unconsc|unrespons|collaps|faint|passed out"),
    (r"\b(?:slurred|slurring)\b", r"slur"), (r"\bst\s+elevation\b", r"st\W*elevation"),
)
_DENIED = re.compile(r"\b(?:no|not|without|denies|never|nahi+n?|illa+i?|isn'?t|wasn'?t)\b[^.,;]{0,25}$", re.I)


def _words_back(text: str, start: int, at: int, count: int) -> int:
    words = list(re.finditer(r"\S+", text[start:at]))[-count:]
    return start + words[0].start() if words else at


def _words_on(text: str, at: int, end: int, count: int) -> int:
    words = list(re.finditer(r"\S+", text[at:end]))[:count]
    return at + words[-1].end() if words else at


def _check_missed_findings(f: dict[str, FieldResult], model: dict[str, Any], transcript: str) -> None:
    """Llama left "his right arm is broken with a cut on his head" out of a fall from a ladder. Offer the spoken words."""
    kept = " ".join([*_texts(model.get("symptoms")), *_texts(model.get("chief_complaint")), *_texts(model.get("medical_history")),
                     *_texts(model.get("interventions")), *_texts(model.get("consciousness"))])
    clauses: dict[tuple[int, int], list[tuple[int, int]]] = {}  # where a sentence part is -> the findings in it
    for said, stems in _FINDINGS:
        for m in re.finditer(said, transcript, re.I):
            start = max((transcript.rfind(c, 0, m.start()) for c in ".,;?!\n"), default=-1) + 1
            if re.search(stems, kept, re.I) or _DENIED.search(transcript[start:m.start()]):
                continue
            end = min((i for i in (transcript.find(c, m.end()) for c in ".,;?!\n") if i >= 0), default=len(transcript))
            clauses.setdefault((start, end), []).append(m.span())
    missed: list[str] = []
    for (start, end), found in clauses.items():
        groups = [(start, end)]
        if len(transcript[start:end].split()) > 12:  # speech without pauses: only the words around each finding
            groups = []
            for a, b in sorted(found):
                if groups and len(transcript[groups[-1][1]:a].split()) <= 6:
                    groups[-1] = (groups[-1][0], b)
                else:
                    groups.append((a, b))
            groups = [(_words_back(transcript, start, a, 3), _words_on(transcript, b, end, 3)) for a, b in groups]
        for a, b in groups:
            clause = re.sub(r"^(?:(?:and|also|but|with|so|he|she|his|her|the|patient|is|has|had|having|there|a|an|ago)\s+)+", "",
                            transcript[a:b].strip(), flags=re.I)
            if clause and clause not in missed:
                missed.append(clause)
    if not missed:
        return
    r = f["symptoms"]
    guessed = "" if r.alternatives_heard or not r.alternatives else f" The AI also guessed, unheard: {', '.join(map(str, r.alternatives))}."
    heard = [a for a in r.alternatives if r.alternatives_heard]
    f["symptoms"] = FieldResult(value=r.value, status=FieldStatus.UNCERTAIN, alternatives=[*heard, *missed],
                                reason="This was said, but the AI left it out. Please confirm." + guessed)


_EVENTS = re.compile(r"\b(?:(?:possible|suspected)\s+)?(?:asthma(?:tic)?\s+attack|heart\s+attack|cardiac\s+arrest|stroke|"
                     r"(?:road|bike|car)\s+accident|anaphyla\w+)\b", re.I)


def _check_missed_event(f: dict[str, FieldResult], model: dict[str, Any], transcript: str) -> None:
    """"had an asthma attack" became the main problem "breathlessness"."""
    kept = " ".join(x for n in ("chief_complaint", "symptoms", "medical_history") for x in _texts(model.get(n))).lower()
    for m in _EVENTS.finditer(transcript):
        before = transcript[max(0, m.start() - 30):m.start()]
        if _DENIED.search(before) or re.search(r"\b(?:history|previous|previously|past|earlier)\b", before, re.I) or m.group(0).split()[-1].lower() in kept \
                or re.match(r"[^.,;]{0,20}\b(?:years?|months?)\s+(?:ago|back)\b", transcript[m.end():], re.I):
            continue
        r = f["chief_complaint"]
        f["chief_complaint"] = FieldResult(value=r.value, status=FieldStatus.UNCERTAIN, alternatives=[m.group(0)],
                                           reason=f'"{m.group(0)}" was said. Please confirm the main problem.')
        return


def _unused_numbers(f: dict[str, FieldResult], onset: SymptomOnset, text: str) -> list[str]:
    """A vital whose label was misheard would otherwise vanish: "शुभर 150" (sugar) on GH_TEST_002."""
    used = " ".join(str(x) for r in f.values() for x in (r.value, *r.alternatives, *r.corrected_from)) + f" {onset.as_stated}"
    seen = set(re.findall(r"\d+", used)) | {str(onset.minutes_ago)}
    spoken = re.findall(r"(?<![\d.])\d{2,3}(?!\d|\.\d)", re.sub(r"(?i)sp\s*[o0]\s*2|\b(?:out\s+of|/)\s*15\b", "", text))
    return [n for n in dict.fromkeys(spoken) if n not in seen]


def check_extraction(model: dict[str, Any], transcript: str) -> tuple[HandoverData, dict[str, FieldResult]]:
    text = convert_numbers(transcript)[0]
    f: dict[str, FieldResult] = {
        "patient.age": check_number("age", model.get("age"), text),
        "patient.sex": _check_sex(model.get("sex"), text),
    }
    for v in ("blood_pressure", "pulse", "respiratory_rate", "spo2", "blood_glucose", "temperature"):
        f[f"vitals.{v}"] = check_number(v, model.get(v), text)
    gcs = _mentions("gcs", text)  # the model is not asked for it, so the rules alone read it
    f["vitals.gcs"] = check_number("gcs", gcs[-1].value if gcs else None, text)
    f["eta_minutes"] = check_number("eta_minutes", model.get("eta_minutes"), text)
    onset, f["symptom_onset"] = _check_onset(model.get("symptom_onset"), text)
    for name in ("chief_complaint", "consciousness"):
        value = (str(model.get(name) or "").strip()) or None
        key = "vitals.consciousness" if name == "consciousness" else name
        if not value or value.lower() in _NOTHING:
            f[key] = FieldResult()
        elif _unsupported([value], transcript):
            f[key] = FieldResult(status=FieldStatus.UNCERTAIN, alternatives=[value], alternatives_heard=False,
                           reason="This was not found in the transcript. Please confirm.")
        else:
            f[key] = FieldResult(value=_keep_doubt(value, transcript), status=FieldStatus.EXTRACTED)

    lists = {n: _texts(model.get(n)) for n in ("symptoms", "medical_history", "allergies", "interventions")}
    denied = re.search(r"\b(?:no|nil|nahi+n?|illa+i?)\b[^.,;]{0,25}\ballerg|\ballerg\w*\s+(?:nahi+n?|illa+i?|none|nil)\b|[एअ]लर्जी\S*\s*नहीं|அலர்ஜி\S*\s*(?:எதுவும்\s*)?(?:இல்ல|கிடையாது)|అలర్జీ\S*\s*(?:ఏమీ\s*|ఏవీ\s*)?(?:లేదు|లేవు)|\b(?:doesn'?t|don'?t|does\s+not|do\s+not)\s+have\s+any\s+(?:\w+\s+){0,2}allerg|\bnot\s+allergic\b(?!\s+to\s+(?!any))", transcript, re.I)
    if denied:
        lists["allergies"] = ["none"]
    elif any(re.fullmatch(r"(?:no|none|nil|no known.*|nkda)", a, re.I) for a in lists["allergies"]):
        # "No allergies" must have been said: silence is not the same as none
        lists["allergies"] = []
    for name in ("symptoms", "medical_history", "interventions"):
        lists[name] = [x for x in lists[name] if x.lower() not in _NOTHING]
    if not re.search(r"diabet|sugar|madhumeh|डा[इय]ब|मधुमेह|शुगर|டயாப|டையப|சர்க்கரை|சுகர்", transcript, re.I):
        # Llama copies this example out of its own instructions when diabetes was never mentioned
        lists["medical_history"] = [x for x in lists["medical_history"] if x.lower() != "not diabetic"]
    for name, items in list(lists.items()):
        odd = [] if items == ["none"] else _unsupported(items, transcript)
        lists[name] = kept = items if items == ["none"] else [_keep_doubt(x, transcript) for x in items if x not in odd]
        if odd:
            f[name] = FieldResult(value=kept or None, status=FieldStatus.UNCERTAIN, alternatives=odd,
                                  alternatives_heard=False,
                           reason="Not found in the transcript, so not filled in. Please confirm.")
        else:
            f[name] = FieldResult(value=kept, status=FieldStatus.EXTRACTED) if kept else FieldResult()
    _check_missed_treatment(f, lists["interventions"], transcript)
    _check_missed_findings(f, model, transcript)
    _check_missed_event(f, model, transcript)
    if not lists["allergies"] and re.search(r"allerg|एलर्जी|अलर्जी|அலர்ஜி|అలర్జీ", transcript, re.I):
        f["allergies"] = FieldResult(status=FieldStatus.UNCERTAIN, reason="An allergy was mentioned but not captured. Please confirm.")

    # The model's own remarks are kept only if they quote something that was said
    _add_heard(f, transcript)
    _add_heard_findings(f, model, transcript)
    _check_not_awake(f, transcript)
    f["interventions"], not_given_notes = check_not_given(f["interventions"], [transcript])  # last: everything above may add a treatment
    lists["interventions"] = f["interventions"].value or []
    uncertainties = [u for u in _texts(model.get("unclear_statements"))
                     if len(u.split()) >= 2 and u.lower().strip(". ") in text.lower() and not _CORRECTION.fullmatch(u.strip())]
    for name, r in f.items():
        if r.status in (FieldStatus.UNCERTAIN, FieldStatus.CONFLICTING):
            options = f" Options: {' / '.join(map(str, r.alternatives))}." if r.alternatives else ""
            uncertainties.append(f"{name}: {r.reason}{options}")
    uncertainties += not_given_notes
    uncertainties += [f"The number {n} was spoken but is not used in any field. Please check." for n in _unused_numbers(f, onset, text)]
    data = HandoverData(
        patient=Patient(age=f["patient.age"].value, sex=f["patient.sex"].value),
        chief_complaint=f["chief_complaint"].value,
        symptom_onset=onset,
        vitals=VitalSigns(**{k.split(".")[1]: r.value for k, r in f.items() if k.startswith("vitals.")}),
        eta_minutes=f["eta_minutes"].value,
        uncertainties=uncertainties,
        missing_fields=[n for n in REQUIRED if f[n].status is FieldStatus.MISSING],
        **lists,
    )
    return data, f
