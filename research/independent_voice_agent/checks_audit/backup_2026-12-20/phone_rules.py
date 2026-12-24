"""From what the phone heard to the fields on the screen. Every value is a question to the paramedic, never a decision."""
import json
import re

from app.utils.fact_check import check_extraction
from spellings import normalise

NUMBERS = ("patient.age", "symptom_onset", "eta_minutes", "vitals.blood_pressure", "vitals.pulse", "vitals.respiratory_rate", "vitals.spo2",
           "vitals.blood_glucose", "vitals.temperature", "vitals.gcs")
WORDS = ("patient.sex", "chief_complaint", "symptoms", "medical_history", "allergies", "vitals.consciousness", "interventions")
NEEDED = ("patient.age", "patient.sex", "chief_complaint", "vitals.blood_pressure", "vitals.pulse", "vitals.spo2", "eta_minutes", "allergies",
          "symptoms", "vitals.consciousness", "interventions")
MORE = ((r"இர\s*நூ(?=[தற])", "இருநூ"), (r"குளுகோஸ்", "குளுக்கோஸ்"), (r"(?:நைன்ட்டி)", "நைன்டி"), (r"ட்வெண்ட்டி|டுவெண்ட்டி|டுவெண்டி|ட்வென்டி", "டுவென்ட்டி"),
        (r"உடஞ்", "உடைஞ்"), (r"(ர|இர)த்தம்\s+(நிறைய|ரொம்ப)\s+", r"\2 \1த்தம் "), (r"முளி(?=ச்)", "முழி"))


_NUMBER = r"(?:ஒன்|நூ|இரு|முப்|நாற்|நாப்|ஐம்|அம்ப|அறு|எழு|எண்|தொண்)"
BEFORE = ((rf"ப்ப(?=\s+(?:வந்து\s+)?{_NUMBER})", "பிபி"), (r"(?:ஸ்போட்|ஸ்போ(?:\s+டூ?)?)(?:\s+நூ)?(?=\s+தொண்)", "எஸ்பிஓ டூ"), (r"(?<=டி )ஃபை(?=\s)", "ஃபைவ்"), (r"அம்\s+(?=[ஐஅ]ம்ப)", ""), (r"வய(?:சா|தா)ன(?=\s)", "வயசு"))


def prepare(text, language):
    # A word begun and said again: "மு முப்பது"
    text = re.sub(r"(?<!\S)(\S{1,3})\s+(?=\1\S)", "", text)
    if language != "ta":
        return text
    for pattern, word in BEFORE:
        text = re.sub(rf"(?<!\S){pattern}", word, text) if not pattern.startswith("(?<") else re.sub(pattern, word, text)
    text = normalise(text)
    for pattern, word in MORE:
        text = re.sub(pattern, word, text)
    return text


def _number(value):
    m = re.match(r"(\d+) (minutes?|hours?) ago", str(value))
    return int(m.group(1)) * (60 if m.group(2).startswith("hour") else 1) if m else value


def _flat(r):
    out = []
    for x in [r.value, *(r.alternatives if r.alternatives_heard else [])]:
        out += [str(i) for i in (x if isinstance(x, list) else [x]) if i not in (None, "")]
    return list(dict.fromkeys(out))


def read(texts, language):
    """`texts`: one or two listens of the same speech. Returns {field: {options, ask, note}} and notes."""
    reads = [check_extraction({}, prepare(t, language)) for t in texts if t.strip()]
    fields, notes = {}, []
    for name in NUMBERS:
        heard = [[_number(x) for x in ([r[name].value] if r[name].value is not None else r[name].alternatives if r[name].alternatives_heard else [])] for _, r in reads]
        options = list(dict.fromkeys(x for h in heard for x in h))
        back = list(dict.fromkeys(_number(x) for _, r in reads for x in r[name].corrected_from if _number(x) not in options))
        mentioned = any(r[name].status.value == "uncertain" for _, r in reads)
        note = ""
        if len(options) > 1:
            note = "Heard in different ways. Choose the right one."
        elif options and not all(heard):
            note = "Heard in only one of two listens. Please check."
        elif not options and mentioned:
            note = "This was mentioned, but the number was not understood. Please enter it."
        elif back:
            note = f"Corrected while speaking, from {', '.join(map(str, back))}."
        fields[name] = {"options": options, "note": note, "ask": len(options) > 1 or (bool(options) and not all(heard)) or (not options and mentioned)}
    for name in WORDS:
        options = list(dict.fromkeys(x for _, r in reads for x in _flat(r[name])))
        options = [x for x in options if not any(x != y and x in y for y in options)]  # "bike accident" already says "accident"
        reason = next((r[name].reason for _, r in reads if r[name].reason and not _flat(r[name])), "") or ""
        if name == "interventions":
            reason = next((r[name].reason for _, r in reads if r[name].reason and "not" in r[name].reason.lower() and "given" in r[name].reason), "") or ""
        if name == "allergies" and "none" in options and len(options) > 1:
            reason = "Both an allergy and no allergies were heard. Please listen again."
        fields[name] = {"options": options, "note": reason, "ask": bool(reason) or (name in ("patient.sex", "vitals.consciousness") and len(options) > 1)}
    for data, _ in reads:
        for u in data.uncertainties:
            if ("NOT given" in u or u.startswith("The number")) and not re.match(r"[a-z_.]+: ", u):
                notes.append(u)
    used = {d for f in fields.values() for x in f["options"] for d in re.findall(r"\d+", str(x))}
    notes = [n for n in dict.fromkeys(notes) if not (n.startswith("The number") and n.split()[2] in used)]
    if not fields["allergies"]["options"]:  # any allergy, not only those the checks know: the word as it was heard
        said = [m.group(1) for t in texts for m in re.finditer(r"(\S+)\s+(?:அலர்ஜி|அலெர்ஜி|எலர்ஜி)\s+இருக்|(?<!\S)(\S+)\s+(?:से\s+)?(?:एलर्जी|अलर्जी)\s+(?:है|हैं)(?!\S)", t) if m.group(1)]
        said = [x for x in said if x not in ("இருக்கு", "எந்த", "ஒரு", "ட்ரக்", "ட்ருக்", "है", "में", "को", "कोई", "ड्रग")]
        if said:
            fields["allergies"] = {"options": list(dict.fromkeys(said)), "ask": True, "note": "Written as it was heard. Please check the name."}
    for name in NEEDED:  # an empty one is never passed over in silence
        if not fields[name]["options"] and not fields[name]["note"]:
            fields[name].update(ask=True, note="Not heard. Type it, or tap \"Not said\".")
    seen, short = set(), []
    for n in notes:  # both listens heard "painkiller ... NOT given"
        about = n.rsplit('": ', 1)[-1]
        if about not in seen or "NOT given" not in n:
            short.append(n)
        seen.add(about)
    return {"fields": fields, "notes": short}


def read_json(texts, language):
    return json.dumps(read(json.loads(texts), language), ensure_ascii=False)
