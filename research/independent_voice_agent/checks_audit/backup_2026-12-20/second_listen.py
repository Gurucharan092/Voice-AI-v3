"""Hindi and Tamil recordings are heard twice: by the model for that language, and by the main model, which writes
English. This module compares the two. It never decides between different values: the paramedic sees both.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from app.schemas.handover import FieldResult, FieldStatus, HandoverData, Patient, SymptomOnset, VitalSigns
from app.utils.fact_check import RANGES, REQUIRED, _unused_numbers, check_extraction
from app.utils.not_given import check_not_given
from app.utils.number_words import convert_numbers

U, C, M = FieldStatus.UNCERTAIN, FieldStatus.CONFLICTING, FieldStatus.MISSING
NUMBERS = ("patient.age", "vitals.blood_pressure", "vitals.pulse", "vitals.respiratory_rate", "vitals.spo2", "vitals.blood_glucose",
           "vitals.temperature", "vitals.gcs", "eta_minutes", "symptom_onset")
LISTS = ("symptoms", "medical_history", "allergies", "interventions")
BOTH = "Heard in both listens. Please confirm."
ALIKE = "Similar in both listens. Please check the words."
ONE = "Heard in only one of two listens. Please check it."
DIFFERENT = "The two listens heard different things. Please listen and choose."
# A translation makes up "he" and "his" where Tamil does not say, so only these words count
_SAYS_SEX = {"female": r"\b(?:female|woman|lady|girl)\b", "male": r"\b(?:male|man|gentleman|boy)\b"}
_PLACES = (r"stair|steps", r"\bbed\b", r"tree", r"ladder", r"roof|terrace|floor", r"bike|bicycle|scooter", r"\bcar\b")
# Different words for the same thing
_SAME = (r"^(?:in\s+|severe\s+|a\s+lot\s+of\s+)*pain$", r"broke|fractur", r"\bfall|\bfell|fallen", r"vomit", r"bleed|blood loss", r"sweat", r"seiz|fits|convuls", r"diabet|sugar patient",
         r"asthma", r"insulin|insulant", r"breath", r"accident|crash", r"bandag", r"splint", r"pain\s*killer", r"dextrose|glucose", r"\biv\b", r"oxygen",
         r"nebul", r"aspirin", r"penicillin", r"faint|dizz|unconsc|collaps", r"injur|wound", r"fever", r"headache", r"chest", r"abdom|stomach",
         r"heart attack", r"stroke|paraly", r"blood pressure|hypertens")
_LEVELS = ((r"not\s+con|not\s+alert|not\s+awake|not\s+resp|unresp|unconsc", "not awake"), (r"confus|disorient", "confused"), (r"drows|sleepy", "drowsy"),
           (r"alert|awake|conscious|sens|talk|orient", "awake"))


def _heard(r: FieldResult) -> list[Any]:
    """What was really heard: never the AI's own guesses."""
    out = [r.value] if r.value not in (None, []) else []
    return out + [a for a in r.alternatives if r.alternatives_heard and a not in out]


def _key(name: str, value: Any) -> Any:
    if name == "symptom_onset":
        m = re.search(r"(\d+)\s*(h)?", convert_numbers(str(value))[0], re.I)
        return int(m.group(1)) * (60 if m.group(2) else 1) if m else str(value).lower()
    return value


def _possible(name: str, value: Any) -> bool:
    """"SPO2 907" is no reading at all, so it is not offered."""
    if name == "vitals.blood_pressure":  # "DP100. 40 by 80" was 140/80 cut in two
        high, low = map(int, str(value).split("/"))
        return high > low
    limits = RANGES.get(name.split(".")[-1])
    return not limits or not isinstance(value, (int, float)) or limits[0] <= value <= limits[1]


def _numbers(name: str, native: FieldResult, english: FieldResult) -> FieldResult:
    a, b = [x for x in _heard(native) if _possible(name, x)], [x for x in _heard(english) if _possible(name, x)]
    unread = next((r for r in (native, english) if r.status is U and "was corrected" in (r.reason or "")), None)
    if unread and len({_key(name, x) for x in a + b}) < 2:
        return FieldResult(status=U, reason=unread.reason)  # whatever else was heard may be the value that was taken back
    if not a and not b:
        # "The breathing rate was mentioned but not understood" is worth keeping; a guess by the AI is not
        mentioned = next((r for r in (native, english) if r.status is U and not r.alternatives), None)
        return mentioned or FieldResult()
    if not a or not b:
        r = native if a else english
        return FieldResult(value=r.value if len(a or b) == 1 and r.value is not None else None, status=U,
                           alternatives=[] if r.value is not None and len(a or b) == 1 else (a or b), corrected_from=r.corrected_from, reason=ONE)
    keys_a = [_key(name, x) for x in a]
    taken_back = [_key(name, x) for x in native.corrected_from]
    match = next((x for x, k in zip(a, keys_a) if k in [_key(name, y) for y in b]), None)
    if match is not None and len(a) == 1:
        return FieldResult(value=match, status=U, corrected_from=native.corrected_from, reason=BOTH)
    if match is not None:  # the one they share may be the value that was taken back, so the first listen's order stays
        return FieldResult(status=native.status, alternatives=a, corrected_from=native.corrected_from, reason=native.reason)
    if len(a) == 1 and _key(name, b[0]) in taken_back:  # the English one missed the correction
        return FieldResult(value=a[0], status=U, corrected_from=native.corrected_from, reason="Corrected while speaking. Please confirm.")
    return FieldResult(status=C, alternatives=[*a, *b], corrected_from=native.corrected_from, reason=DIFFERENT)


def _same(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    sides = [{s for s in ("left", "right") if s in x} for x in (a, b)]
    if sides[0] and sides[1] and not sides[0] & sides[1]:
        return False  # "left leg" and "right leg" are never the same
    places = [{p for p in _PLACES if re.search(p, x)} for x in (a, b)]
    if places[0] and places[1] and not places[0] & places[1]:
        return False  # "fell from his bed" was the second listen's version of "fell down the stairs"
    return a == b or any(re.search(p, a) and re.search(p, b) for p in _SAME)


def _without_lone_numbers(items: list[str], spoken: str) -> tuple[list[str], list[str]]:
    """"SPO2 has given a pain killer in 907": a number next to a medicine looks like a dose, so it must be in both listens."""
    known, out, dropped = set(re.findall(r"\d+", spoken)), [], []
    for item in items:
        lone = [n for n in re.findall(r"\d+", item) if n not in known]
        for n in lone:
            item = re.sub(rf"\(?\b{n}\b\s*(?:mg|ml|mcg|milligrams?|g)?\b\)?", "", item)
        dropped += lone
        out.append(re.sub(r"\s{2,}", " ", item).strip(" ,()"))
    return [x for x in out if x], dropped


def _items(name: str, native: FieldResult, english: FieldResult, spoken: str) -> FieldResult:
    def flat(r: FieldResult) -> list[str]:
        out: list[str] = []
        for x in _heard(r):
            out += [str(i) for i in (x if isinstance(x, list) else [x]) if str(i) not in out]
        return out

    a = flat(native)
    b, lone = _without_lone_numbers(flat(english), spoken)
    if name == "allergies" and ("none" in a) != ("none" in b) and a and b:
        said = [x for x in a + b if x != "none"]
        return FieldResult(status=C, reason=f'One listen heard "{", ".join(said)}", the other heard no allergies. Please listen and enter it.')
    # English first: it has more detail. Then whatever only the first listen heard.
    out: list[str] = []
    for x in [*b, *a]:
        if not any(_same(x, y) for y in out):
            out.append(x)
    if not out:
        return next((r for r in (native, english) if r.status is U and not r.alternatives), FieldResult())
    agreed = all(any(_same(x, y) for y in b) for x in a) and all(any(_same(x, y) for y in a) for x in b)
    reason = ALIKE if agreed else "Put together from two listens. Please check each one."
    if lone:
        reason += f" A number ({', '.join(lone)}) was heard only once and left out: add the dose if there was one."
    return FieldResult(value=out, status=U, reason=reason)


def _level(value: Any) -> str:
    return next((name for p, name in _LEVELS if re.search(p, str(value), re.I)), str(value).lower())


def _one_of(native: FieldResult, english: FieldResult, same: Any) -> FieldResult:
    a, b = _heard(native), _heard(english)
    out: list[Any] = []
    for x in (*b, *a):
        if not any(same(str(x), str(y)) for y in out):
            out.append(x)
    if not out:
        return FieldResult()
    if len(out) == 1:
        return FieldResult(value=out[0], status=U, reason=ALIKE if a and b else ONE)
    return FieldResult(status=C if a and b else U, alternatives=out, reason=DIFFERENT if a and b else ONE)


def _sex(native: FieldResult, english: str) -> FieldResult:
    a = _heard(native)
    b = [s for s, p in _SAYS_SEX.items() if re.search(p, english, re.I)]
    if len(b) != 1:
        return native if a else FieldResult()
    if a == b:
        return FieldResult(value=b[0], status=U, reason=BOTH)
    if not a:
        return FieldResult(value=b[0], status=U, reason=ONE)
    return FieldResult(status=C, alternatives=[b[0], *(x for x in a if x != b[0])], reason=DIFFERENT)


def _drop_repeats(f: dict[str, FieldResult]) -> None:
    """"talking" and "fall down" are no symptoms when consciousness and the main problem already say them."""
    r = f["symptoms"]
    if not r.value:
        return
    levels = {_level(x) for x in _heard(f["vitals.consciousness"])}
    main = " / ".join(map(str, _heard(f["chief_complaint"])))
    r.value = [x for x in r.value if not (len(x.split()) <= 3 and _level(x) in levels and _level(x) != x.lower().strip() or x.lower() in levels)
               and not (re.search(r"\bfall|\bfell|accident", x, re.I) and len(x.split()) <= 3 and re.search(r"fall|fell|accident", main, re.I))]
    if not r.value:
        f["symptoms"] = FieldResult()


def compare_listens(model: dict[str, Any], transcript: str, english: str) -> tuple[HandoverData, dict[str, FieldResult]]:
    """`model` is the language model's answer for the English version. Nothing that comes out of here is certain."""
    first, native = check_extraction({}, transcript)
    second, other = check_extraction(model, english)
    f = {name: _numbers(name, native[name], other[name]) for name in NUMBERS}
    f["patient.sex"] = _sex(native["patient.sex"], english)
    f["chief_complaint"] = _one_of(native["chief_complaint"], other["chief_complaint"], _same)
    f["vitals.consciousness"] = _one_of(native["vitals.consciousness"], other["vitals.consciousness"], lambda x, y: _level(x) == _level(y))
    if f["chief_complaint"].status is C:
        f["chief_complaint"].reason = "More than one problem was heard. Please choose the main one."
    spoken = convert_numbers(transcript)[0]
    for name in LISTS:
        f[name] = _items(name, native[name], other[name], spoken)
    f["interventions"], not_given_notes = check_not_given(f["interventions"], [transcript, english])
    _drop_repeats(f)
    f = {name: f[name] for name in native}  # the usual order

    onset = SymptomOnset()
    if f["symptom_onset"].value:
        onset = next((d.symptom_onset for d in (first, second) if d.symptom_onset.minutes_ago is not None), SymptomOnset(as_stated=str(f["symptom_onset"].value)))
    unused = _unused_numbers(f, onset, convert_numbers(transcript)[0])
    notes = [u for u in second.uncertainties if not any(u.startswith((f"{n}: ", "The number")) for n in f)]
    notes = list(dict.fromkeys([*notes, *not_given_notes]))
    data = HandoverData(
        patient=Patient(age=f["patient.age"].value, sex=f["patient.sex"].value), chief_complaint=f["chief_complaint"].value, symptom_onset=onset,
        vitals=VitalSigns(**{k.split(".")[1]: r.value for k, r in f.items() if k.startswith("vitals.")}), eta_minutes=f["eta_minutes"].value,
        uncertainties=[*notes, *(f"{n}: {r.reason}" for n, r in f.items() if r.status in (U, C)),
                       *(f"The number {n} was spoken but is not used in any field. Please check." for n in unused)],
        missing_fields=[n for n in REQUIRED if f[n].status is M], **{n: f[n].value or [] for n in LISTS})
    return data, f
