"""From what the phone heard to the fields on the screen. Every value is a question to the paramedic, never a decision."""
import json
import re
import unicodedata

from app.utils.fact_check import check_extraction
from app.utils.number_words import _TABLE, _fold, convert_numbers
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
    # "aspirin nod given", "aspirin n given" (23 December): "not", misheard, right before "given"
    text = re.sub(r"\b(?:nod|knot|nut|n|nt|naught)\s+(?=(?:yet\s+)?(?:given|placed|started|done|applied)\b)", "not ", text, flags=re.I)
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


# Values that do happen, but rarely enough that a mishearing is the likelier story. Shown as a question, never filled by themselves.
USUAL = {"patient.age": (10, 110), "vitals.blood_glucose": (50, 450), "vitals.spo2": (80, 100), "vitals.pulse": (40, 180), "vitals.respiratory_rate": (6, 40)}


def _partner(v):
    """13 and 30 sound alike in English ("thirteen", "thirty"), and so do 14/40 ... 19/90, also after a hundred."""
    r, base = v % 100, v - v % 100
    return base + ((r - 10) * 10 if 13 <= r <= 19 else r // 10 + 10 if r in range(30, 100, 10) else 0) if (13 <= r <= 19 or r in range(30, 100, 10)) else None


def _english_teen_or_ty(texts, language):
    """Numbers that ended with an English "-teen" or "-ty" word, in any script ("thirteen", "ఫోర్టీ", "फोर्टीन")."""
    out = set()
    for t in texts:
        for c in convert_numbers(prepare(t, language))[1]:
            e = _TABLE.get(_fold(c.spoken.split()[-1]))
            if e and e[2] in ("en", "en-ta") and (e[0] == "whole" and 13 <= e[1] <= 19 or e[0] == "tens" and 30 <= e[1] <= 90):
                out.add(c.value)
    return out


def _unusual(name, value):
    if name == "vitals.blood_pressure":
        m = re.match(r"(\d+)/(\d+)$", str(value))
        s, d = (int(m.group(1)), int(m.group(2))) if m else (0, 0)
        # also a gap between the two that is rarely seen: "107/95" was "160/95" misheard
        return bool(m) and not (70 <= s <= 230 and 35 <= d <= 140 and 20 <= s - d <= 110)
    lo, hi = USUAL.get(name, (float("-inf"), float("inf")))
    try:
        return not lo <= float(value) <= hi
    except (TypeError, ValueError):
        return False


# --- The main problem, by words that name it ---
BLOOD_VOMIT = r"vomit\w*\s+(?:of\s+)?blood|blood\w*\s+vomit\w*|ரத்த\S*\s*வாந்தி|[ख़खक]ून\s*की\s*उल्टी|రక్త\S*\s*వాంతి\S*"
# Fainting, or a sudden fall with no height or trip named: the fall may come from fainting, so the paramedic says which is the main problem
FAINTED = r"faint\w*|collaps\w*|மயக்கம்\s*(?:போட்|வந்|ஆகி)\S*|बेहोश\s*हो\S*|స్పృహ\s*తప్ప\S*|కళ్లు\s*తిరిగి\s*పడ\S*"
SUDDEN = r"\bsudden\w*|திடீர்\S*|சடன்\S*|अचानक|सडन\S*|సడన్\S*|అకస్మాత్తుగా|ఉన్నట్టుండి"
HEIGHT = r"stairs?|terrace|roof|ladder|bike|tree|slipp\w*|மாடி\S*|படி\S*|ஏணி\S*|மரத்\S*|பைக்\S*|வழுக்\S*|छत|सीढ़\S*|बाइक|पेड़|फिसल\S*|మేడ\S*|మెట్ల\S*|చెట్టు\S*|బైక్\S*|జారి\S*"

# The list picker's guess of the main problem is filled by itself only when one of these words was said for it.
CHIEF = {
    "Breathing difficulty": lambda: SYMPTOMS["breathing difficulty"] + "|" + HISTORY["asthma"],
    "Chest pain": lambda: SYMPTOMS["chest pain"] + r"|நெஞ்சு\s*வலி\S*|नेञ्च",
    "Abdominal pain": lambda: SYMPTOMS["abdominal pain"] + r"|வயி[றத்]\S*\s+(?:\S+\s+)?வலி\S*|पेट\s*(?:में\s*)?\S*\s*दर्द|కడుపు\s*నొప్పి\S*",
    "Vomiting": lambda: SYMPTOMS["vomiting"],
    "Fever": lambda: SYMPTOMS["fever"],
    "Bleeding": lambda: SYMPTOMS["bleeding"] + "|" + BLOOD_VOMIT,
    "Seizure": lambda: SYMPTOMS["seizure"] + r"|[झज]टके",
    "Unconscious or fainted": lambda: SYMPTOMS["dizzy"] + r"|unconscious|collaps\w*|மயக்க\S*|बेहोश\S*|స్పృహ\s*(?:లేదు|కోల్పో\S*|తప్ప\S*)",
    "Stroke signs": lambda: HISTORY["stroke"] + "|" + SYMPTOMS["weakness on one side"] + "|" + SYMPTOMS["slurred speech"],
    "Fall": lambda: r"\bf[ae]ll\w*|விழுந்\S*|விழுந்த\S*|கீழ\S*\s*விழ\S*|गिर\S*|పడిపో\S*|పడ్డా\S*|జారి\s*పడ\S*",
    "Road accident": lambda: r"accident|crash\w*|ஆக்[சஸ]ிடெ[ண்ன]்\S*|ஆக்சிடன்\S*|விபத்\S*|एक्सीडें\S*|एक्सिडें\S*|दुर्घटना|యాక్సిడెంట్\S*|ప్రమాద\S*",
    "Burns": lambda: r"\bburn\w*|hot\s+oil|சுடு\s*எண்ண\S*|गर[मम्]\s*तेल|जले|बर्न\S*|వేడి\s*నూనె|தீக்காய\S*|சுடு\s*\S*|எரிந்\S*|தீ\s*பிடி\S*|जल\s*(?:गय|गए|गई|गया)\S*|जला\S*|झुलस\S*|కాలి(?:న|ంది|పో)\S*|బర్న్\S*",
    "Poisoning or overdose": lambda: r"poison\w*|overdose|sleeping\s+(?:pills|tablets)|ஸ்லீப்பிங்\s*(?:பில்|டேப்ல)\S*|स्लीपिंग\s*(?:पिल|टैबले)\S*|స్లీపింగ్\s*(?:పిల్|ట్యాబ్లె|టాబ్లె)\S*|விஷ\S*|மாத்திரை\S*\s*நிறைய|தூக்க\s*மாத்திர\S*|ज़?हर\S*|नींद\s*की\s*गोलि\S*|गोलियां\s*ज़?्यादा|ओवरडोज़?|విష\S*|నిద్ర\s*మాత్ర\S*|పురుగుల\s*మందు",
    "Allergic reaction": lambda: r"allergic\s+reaction|anaphyla\w*|\bstings?\b|\bbee\b|தேனீ|குளவி|கொட்டி\S*|मधुमक्खी|ततैया|डंक|తేనెటీగ|కందిరీగ|కుట్టి\S*",
    "Low or high sugar": lambda: r"hypo\w*|hyper\w*|(?:sugar|சுகர்|शुगर|షుగర్)\s*(?:\S+\s+)?(?:low|high|குறை\S*|ஏறி\S*|கம்மி\S*|कम|ज़?्यादा|बढ़\S*|గిర\S*|తగ్గ\S*|ఎక్కువ\S*|పెరిగ\S*)",
    "Pregnancy": lambda: r"pregnan\w*|labou?r\s+pain|delivery|கர்ப்ப\S*|ப்ரெக்ன\S*|பிரெக்ன\S*|லேபர்\s*பெயின்|லபர்\s*பெயின்|பிரசவ\S*|டெலிவரி|प्रेग्नें\S*|गर्भ\S*|डिलीवरी|प्रसव|గర్భ\S*|ప్రెగ్నెం\S*|డెలివరీ|ప్రసవ\S*",
}


EVENTS = ("Fall", "Road accident", "Burns", "Poisoning or overdose", "Allergic reaction", "Pregnancy")


def chief_heard(text):
    """Main problems named by a word in the handover (CHOICES label names on the phone)."""
    return [label for label, words in CHIEF.items() if re.search(words(), text, re.I)]


NO_HISTORY = (r"\bno\s+(?:past|previous|prior|known|significant)\s+(?:medical\s+)?(?:history|illness\w*)|\bno\s+medical\s+history|"
              r"(?:முன்னாடி\s+)?எந்த\s+(?:நோயும்|வியாதியும்)\s+இல்ல\S*|कोई\s+(?:भी\s+)?(?:पुरानी\s+)?बीमारी\s+नहीं|ఏ\s+(?:పాత\s+)?(?:జబ్బు|వ్యాధి)\S*\s+(?:కూడా\s+)?లేదు")


def read(texts, language, answering=False):
    """`texts`: one or two listens of the same speech. Returns {field: {options, ask, note}} and notes."""
    reads = [check_extraction({}, prepare(t, language)) for t in texts if t.strip()]
    fields, notes = {}, []
    for name in NUMBERS:
        heard = [[_number(x) for x in ([r[name].value] if r[name].value is not None else r[name].alternatives if r[name].alternatives_heard else [])] for _, r in reads]
        options = list(dict.fromkeys(x for h in heard for x in h))
        back = list(dict.fromkeys(_number(x) for _, r in reads for x in r[name].corrected_from if _number(x) not in options))
        mentioned = any(r[name].status.value == "uncertain" for _, r in reads)
        # A number the checks only guessed from a misheard word ("पच्चाईस" may mean 25) is always a question
        guessed = next((r[name].reason for _, r in reads if r[name].value is None and r[name].alternatives and r[name].status.value == "uncertain" and r[name].reason), "")
        note = ""
        if guessed:
            note = guessed
        elif len(options) > 1:
            note = "Heard in different ways. Choose the right one."
        elif options and not all(heard):
            note = "Heard in only one of two listens. Please check."
        elif not options and mentioned:
            note = "This was mentioned, but the number was not understood. Please enter it."
        elif back:
            note = f"Corrected while speaking, from {', '.join(map(str, back))}."
        ask = bool(guessed) or len(options) > 1 or (bool(options) and not all(heard)) or (not options and mentioned)
        if len(options) == 1 and _unusual(name, options[0]) and not ask:
            # Sugar 19 on the phone test of 22 December was "219" with the first word lost: a rare value is always a question
            note, ask = "Unusual value. Please check it was heard right.", True
        fields[name] = {"options": options, "note": note, "ask": ask}
    # "Thirty minutes ago" came out as "Thirteen minutes ago" (test set, 22 December): an English -teen or -ty number is a question,
    # with both readings offered, when the other reading is also a usual value for that detail
    # (not for a spoken answer to a question: the paramedic is already checking that one detail, and sees the value before the final confirm)
    alike = set() if answering else _english_teen_or_ty(texts, language)
    for name in NUMBERS:
        f = fields[name]
        if len(f["options"]) != 1 or f["ask"]:
            continue
        parts = [int(x) for x in re.findall(r"\d+", str(f["options"][0]))]
        for i, v in enumerate(parts):
            p = _partner(v) if v in alike else None
            other = "/".join(str(p if j == i else x) for j, x in enumerate(parts)) if p else None
            if other and not _unusual(name, other if "/" in other else int(other)):
                f.update(options=[f["options"][0], int(other) if "/" not in other else other], ask=True,
                         note="English \"-teen\" and \"-ty\" numbers sound alike (13 and 30). Which one was said?")
                break
    # A reading whose label was lost ("బపి నూట రెండు బై అరవై ఎనిమిది", "ఎ తొంభై ఆరు పర్సెంట్" on the phone try of 22 December):
    # "102 by 68" can only be a BP, "96 percent" an SpO2. Offered as a question, never filled by itself
    shaped = " ".join(convert_numbers(prepare(t, language))[0] for t in texts)
    taken = {d for n, f in fields.items() for x in f["options"] for d in re.findall(r"\d+", str(x))}
    bp = fields["vitals.blood_pressure"]
    if not bp["options"] and not bp["ask"]:
        for m in re.finditer(r"(?<![\d/])(\d{2,3})\s*(?:/|by|over|बाय|बाई|பை|பி|బై)\s*(\d{2,3})(?![\d/])", shaped, re.I):
            v = f"{m.group(1)}/{m.group(2)}"
            if not _unusual("vitals.blood_pressure", v) and not {m.group(1), m.group(2)} <= taken:
                bp.update(options=[v], ask=True, note=f"Heard \"{m.group(1)} by {m.group(2)}\" without the word BP. Is this the BP?")
                break
    sp = fields["vitals.spo2"]
    if not sp["options"] and not sp["ask"]:
        for m in re.finditer(r"(?<![\d/])(\d{2,3})\s*(?:percent|per\s*cent|%|पर्सेंट|परसेंट|प्रतिशत|பர்சன்ட்|பர்சென்ட்|பெர்சென்ட்|பர்சண்ட்|పర్సెంట్|పర్సెంటు)", shaped, re.I):
            if 70 <= int(m.group(1)) <= 100 and m.group(1) not in taken:
                sp.update(options=[int(m.group(1))], ask=True, note=f"Heard \"{m.group(1)} percent\" without the word SpO2. Is this the SpO2?")
                break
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
        said = [m.group(1) or m.group(2) or m.group(3) for t in texts for m in re.finditer(
            r"(\S+)\s+(?:அலர்ஜி|அலெர்ஜி|எலர்ஜி)\s+இருக்|(?<!\S)(\S+)\s+(?:से\s+)?(?:एलर्जी|अलर्जी)\s+(?:है|हैं)(?!\S)|(?<!\S)(\S+)\s+(?:డ్రగ్స్?\s+)?(?:అలర్జీ|అలెర్జీ)\s+ఉంది", t)]
        said = [x for x in said if x and x not in ("இருக்கு", "எந்த", "ஒரு", "ட்ரக்", "ட்ருக்", "है", "में", "को", "कोई", "ड्रग", "ఏ", "ఏమీ", "కానీ", "డ్రగ్", "డ్రగ్స్", "फिर", "भी", "और", "उन्हें", "उनको")]
        if said:
            names = {sound_of(w): k for k, ws in (("penicillin", "penicillin பெனிசிலின் पेनिसिलिन పెనిసిలిన్"), ("sulfa", "sulfa சல்பா सल्फा సల్ఫా")) for w in ws.split()}
            known = [next((k for k, p in ALLERGY_NAMES.items() if re.fullmatch(p, w, re.I)), None) or names.get(sound_of(w)) for w in said]
            if all(known):
                fields["allergies"] = {"options": list(dict.fromkeys(known)), "ask": False, "note": ""}
            else:
                fields["allergies"] = {"options": list(dict.fromkeys(said)), "ask": True, "note": "Written as it was heard. Please check the name."}
    joined = by_sound(" ".join(prepare(t, language) for t in texts))
    yes, no, both = history_heard(convert_numbers(joined)[0])
    co = fields["vitals.consciousness"]
    co["options"] = list(dict.fromkeys([*co["options"], *conscious_heard(joined)]))
    if co["options"] and co["note"].startswith("Not heard"):
        co.update(ask=False, note="")
    h = fields["medical_history"]
    h["options"] = list(dict.fromkeys([*[o for o in h["options"] if o not in no], *yes]))
    h["denied"] = no
    if both:
        h.update(ask=True, note=f"Said both ways: {', '.join(both)}. Please check.")
    yes, no, both = items_heard(convert_numbers(joined)[0], SYMPTOMS)
    sy = fields["symptoms"]
    # The general checks name "seizure" for "வலிப்பு நோய்" (epilepsy) and "fainting" for "மயக்கத்துல இருக்காங்க" (unconscious now):
    # for these two the phone's own words above decide, so the name stays only if they heard it too (test set, 22 December)
    own = {"seizure": r"seiz|fits", "dizzy": r"dizz|faint|unconscious"}
    sy["options"] = [o for o in sy["options"] if not any(re.search(p, str(o), re.I) and k not in yes for k, p in own.items())]
    sy["options"] = list(dict.fromkeys([*[o for o in sy["options"] if o not in no], *yes]))
    sy["denied"] = no
    cc = fields["chief_complaint"]
    cc["words"] = chief_heard(convert_numbers(joined)[0])
    said = convert_numbers(joined)[0]
    fell = "Fall" in cc["words"] or any(re.search(r"fall|fell", str(o), re.I) for o in cc["options"])
    if fell and (re.search(FAINTED, said, re.I) or re.search(SUDDEN, said, re.I) and not re.search(HEIGHT, said, re.I)):
        # "மயக்கம் போட்டு விழுந்துட்டாங்க" (fainted and fell), "अचानक गिर पड़े" (suddenly fell): the paramedic says which is the main problem
        cc["words"] = [w for w in cc["words"] if w not in ("Fall", "Unconscious or fainted")]
        cc.update(options=list(dict.fromkeys([*cc["options"], "fall", "fainted"])), ask=True, note="A fall and fainting were both heard. Which is the main problem?")
    elif re.search(BLOOD_VOMIT, said, re.I) and any(re.search(r"vomit", str(o), re.I) for o in cc["options"]):
        cc.update(options=[*cc["options"], "bleeding"], ask=True, note="Vomiting blood: is the main problem the bleeding or the vomiting?")
    elif cc["options"] and not cc["ask"] and (events := [w for w in cc["words"] if w in EVENTS]) and not any(
            re.search(r"f[ae]ll|accident|crash|burn|poison|overdose|allerg|sting|pregnan|labou?r", str(o), re.I) for o in cc["options"]):
        # "தேனீ கொத்திடுச்சு ... மூச்சு விட கஷ்டம்" (bee sting, then breathing difficulty): the cause may be the main problem
        cc.update(options=[*cc["options"], events[0]], ask=True, note=f"{events[0]} was also named. Which is the main problem?")
    elif not cc["options"] and len(cc["words"]) == 1:
        # the only main problem named in the handover, offered as a question: a symptom said in passing may not be the main problem
        cc.update(options=[cc["words"][0]], ask=True, note="Only this was named. Is it the main problem?")
    given, both = treatments_heard(joined)
    t = fields["interventions"]
    from app.utils.not_given import TREATMENTS, not_given
    said_not = [TREATMENTS[k][0] for k in not_given(joined) if k in TREATMENTS]  # "a painkiller injection not given yet"
    # and what the checks noted as NOT given ("painkiller injection not given" on the test set was noted, but stayed in the list)
    said_not += [re.escape(m.group(1)) for n in notes for m in re.finditer(r'": (.+?) was NOT given', n)]
    t["options"] = [o for o in dict.fromkeys([*t["options"], *given]) if not any(re.search(w, str(o), re.I) for w in said_not)]
    if both and not t["note"]:
        t.update(ask=True, note=f"Said as given and not given: {', '.join(both)}. Please check.")
    h = fields["medical_history"]
    if not h["options"] and not h["note"] and re.search(NO_HISTORY, " ".join(prepare(t, language) for t in texts), re.I):
        h.update(options=["none"])  # "ఏ పాత జబ్బు లేదు" (no old illness, phone try of 23 December)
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


# --- Spoken answers to the phone's questions (one detail at a time) ---
# The answer is read with the same checks as a handover, by putting the detail's name around it:
# "நூத்தி நாப்பது பை தொண்ணூறு" asked for BP is read as "BP நூத்தி நாப்பது பை தொண்ணூறு".
ASKED_AS = {"patient.age": "{} years old", "vitals.blood_pressure": "BP {}", "vitals.pulse": "pulse {}", "vitals.respiratory_rate": "respiratory rate {}",
            "vitals.spo2": "SpO2 {}", "vitals.blood_glucose": "sugar {}", "vitals.temperature": "temperature {}", "vitals.gcs": "GCS {}",
            "eta_minutes": "reaching the hospital in {} minutes", "symptom_onset": "{} minutes ago"}
# "Not checked", "don't know", "skip": the detail stays empty, and the paramedic sees that on the screen
SKIP = re.compile(r"\b(?:skip|next|not\s+(?:checked|done|taken|measured|known)|don'?t\s+know|no\s+idea|unknown)\b"
                  r"|पता\s*नहीं|नहीं\s*(?:लिया|देखा|चेक)|मालूम\s*नहीं|தெரியல|தெரியாது|எடுக்கல|பாக்கல|செக்\s*பண்ணல|తెలియదు|తెలీదు|చూడలేదు|చెక్\s*చేయలేదు", re.I)


# "Can you repeat the question?": ask it again
REPEAT = re.compile(r"\b(?:repeat|again|pardon|what\s+was\s+the\s+question)\b|ரிபீட்|ரிபேட்|திருப்பி\S*\s+(?:சொல்|கேள்|ரிபீ|ரிபே)|மறுபடி|फिर\s*से|दोबारा|रिपीट|మళ్ళీ|మళ్లీ|రిపీట్", re.I)
# Everyday words for a treatment, heard in spoken answers on the phone ("வலி மருந்து கொடுத்தாச்சு" = painkiller given)
ANSWER_WORDS = {"painkiller": r"|[வப]லி\s*(?:மருந்து|ஊசி)|दर्द\s*(?:का|की)\s*(?:इंजेक्शन|दवा\S*)|నొప్పి\s*(?:మందు|మాత్ర\S*|ఇంజెక్షన్)"}
# --- History and treatments heard by name, and history said as NOT present ---
# The list picker guesses from the whole handover and does not understand "no" ("ஹார்ட் ப்ராப்ளம் ஹிஸ்ட்ரி எதுவும் இல்லை" gave
# Heart disease on 22 December). These words are what was actually said; the phone shows a guess without them as a question.
HISTORY = {
    "asthma": r"asthma\w*|ஆஸ்துமா|ஆஸ்மா|ஆஸ்த்மா|அஸ்மா|ஆஸ்த்துமா|आस्मा|अस्थमा|आसमा|दमा|ఆస్తమా|ఆస్త్మా|ఉబ్బసం",
    "diabetes": r"diabet\w*|டயாபடி\S*|டயபெடி\S*|டையபெடி\S*|சர்க்கரை\s*(?:நோய்|வியாதி)|डायबि\S*|डायबे\S*|मधुमेह|డయాబెటి\S*|చక్కెర\s*వ్యాధి",
    "high blood pressure": r"hypertens\w*|\bhigh\s+(?:blood\s*pressure|bp)\b|(?<!\S)(?:आई|हाई)\s*बी\s*पी(?!\S)|(?<!\S)(?:आईबीपी|हाईबीपी)(?!\S)|ஹை\s*பிபி|హై\s*బీపీ|పిరషర్|பிரஷர்|ब्लड\s*प्रेशर|హై\s*బీపీ",
    "heart disease": r"heart|cardiac|ஹார்ட்|இதய\S*|हार्ट|दिल|హార్ట్|గుండె",
    "stroke": r"stroke|ஸ்ட்ரோக்\S*|பக்கவாத\S*|स्ट्रोक|लकवा|స్ట్రోక్|పక్షవాత\S*",
    # the illness, not one seizure: "வலிப்பு வந்துச்சு" is a seizure now, "வலிப்பு நோய்" is epilepsy
    "epilepsy": r"epilep\w*|வலிப்பு\s*நோய்\S*|मिर्गी|మూర్ఛ\s*(?:వ్యాధి|రోగం)\S*",
    "kidney disease": r"kidney|renal|கிட்னி|சிறுநீரக\S*|किडनी|गुर्दे|కిడ్నీ|మూత్రపిండ\S*",
    "thyroid": r"thyroid|தைராய்டு|தைராய்ட்|थायरॉइड|थायराइड|థైరాయిడ్|థైరాడ్",
}
# BP and sugar also name the readings, so they count as history only with a word like "tablets" or "history" near them
# Whole words only: "ப்ப" is also inside "சாப்பிடாம" (not eating)
SHARED = {"high blood pressure": r"(?<!high )\bbp\b|(?<!high )\bblood\s*pressure|(?<!\S)(?:பிபி|ப்ப|ப்பா|பி\s*பி)(?:க்கு|யும்|ம்)?(?!\S)|(?<!\S)(?:बीपी|बी\s*पी|ब्प)(?!\S)|(?<!\S)ఐ?(?:బీపీ|బిపి|బీ\s*పీ)\S{0,3}(?!\S)",
          "diabetes": r"\bsugar\b|(?<!\S)சுகர்\S*|(?<!\S)शुगर(?!\S)|(?<!\S)షుగర్\S{0,3}(?!\S)"}
HISTORY_CUE = (r"\b(?:tablets?|medicines?|medication|history|patient|problem|known)\b|மாத்திர\S*|ஹிஸ்ட்ரி|பேஷ\S*|நோய்\S*|வியாதி|ப்ராப்ளம்|"
               r"दवा\S*|गोली|हिस्ट्री|बीमारी|मरीज\S*|మాత్ర\S*|హిస్టరీ|జబ్బు|పేషెంట్\S*|వ్యాధి|ప్రాబ్లం")
# Only "no" on its own: "స్ప్లింట్ ఇంకా వేయలేదు" (splint not put yet) says nothing about the illness named before it
_NEG = r"\b(?:no|not|never|nil)\b|(?<!\S)(?:இல்லை|இல்ல|கிடையாது|नहीं|नही|లేదు|లేవు)(?!\S)"
_PRESENT = (r"\b(?:has|have|had|on)\b|இருக்கு\S*|இருக்கா\S*|இருந்த\S*|உண்டு|எடுத்\S*|எடுக்\S*|சாப்பிடு\S*|है|हैं|था|थी|चल\s*रह\S*|ले\s*रह\S*|"
            r"ఉంది|ఉన్నాయి|ఉన్నా\S*|వాడుతు\S*|వేసుకు\S*")
_PRESENT_LOCAL = _PRESENT.replace(r"\b(?:has|have|had|on)\b|", "", 1)  # "இருக்கு", "है", "ఉంది": English "has" after BP is a reading ("BP has dropped")
# A new topic ends what a "no" can refer to: "diabetes அவருக்கு எந்த ட்ரக் எலர்ஜிஸும் கிடையாது" says no allergy, not no diabetes
_BREAK = (r"[.,;!?।]|\b(?:but|however|allerg\w*)\b|ஆனா\S*|லேகிన்|लेकिन|मगर|కానీ|కాని|అయితే|[அஎ]ல[்]?[லெ]?ர்ஜி\S*|[अए]ल[र]्?जी\S*|అల[ర]్?జీ\S*|"
          r"அலெர்ஜி\S*|எலர்ஜி\S*|एलर्जी\S*|अलर्जी\S*|అలర్జీ\S*|అలెర్జీ\S*")
# Spellings the speech models wrote for treatments on the phone tests (not in the app's own list)
TREATMENT_EXTRA = {"aspirin": r"|ஆக்ஸ்பீரியன்\S*|ஆக்ஸ்பிரன்\S*", "nebulizer": r"|நெபி\S*|நெப்ல\S*|\bnab[iu]li\w*|\bnebli\w*|नेबु\S*",
                   "adrenaline": r"|அட்ரல\S*|அட்ரெனல\S*|अड्रेन\S*", "IV line": r"|\bivy\b|\bcanola\b|க\s*நூலா|கேனுலா|कनूला|क\s*नूला|కాన్యులా",
                   "painkiller": ANSWER_WORDS["painkiller"],
                   "splint": r"|स्प\S*[रल]िंट\S*",
                   "bandage": r"|[डट]्र[ेै]सिंग|ड्रेस(?=\s)|டி?ர[ெ]?ஸ்ஸிங்\S*|ட்ரெஸ்ஸிங்\S*|டிரஸ்ஸிங்\S*|\bclean\s+dressing\b"}
# Allergy names in the three scripts, so "पेनिसिलिन से अलर्जी है" is Penicillin, not a word to check
ALLERGY_NAMES = {"penicillin": r"penicil\w*|पे[ंें]*न?ि?सि?ल[िी]न|பெனிசிலின்|பென்சிலின்|பெனிசிலின்|పెన్సిలిన్|పెనిసిలిన్",
                 "sulfa": r"sulfa\w*|sulpha\w*|सल्फा|சல்பா|సల్ఫా"}


def _said_about(name, pattern, text, shared=False):
    """For each time the item is named: "yes" (said, or said to be there), "no" (said NOT to be there)."""
    out = []
    for m in re.finditer(pattern, text, re.I):
        start = max([b.end() for b in re.finditer(_BREAK, text[:m.start()], re.I)] or [0])
        end = next((b.start() + m.end() for b in re.finditer(_BREAK, text[m.end():], re.I)), len(text))
        before, after = text[start:m.start()], text[m.end():end]
        after = " ".join(after.split()[:6])
        if shared and (re.match(r"\s*(?:\S+\s+)?\d", text[m.end():]) or not (re.search(HISTORY_CUE, after, re.I) or re.search(r"\b(?:history\s+of|known|h/o)\s*$", before, re.I) or re.match(rf"\s*(?:\S+\s+)?(?:{_PRESENT_LOCAL})", after, re.I))):
            continue  # "சுகர் 245" is a reading; "BP not checked" says nothing about the patient's past
        if re.search(r"\b(?:suspected|possible|probable|likely|signs?\s+of|symptoms?\s+of|query)\s+(?:a\s+|an\s+)?$", before, re.I):
            continue  # "with a suspected stroke" is the problem now, not a past illness
        if re.search(r"[a-z]", m.group(0), re.I) and not re.search(r"[^\x00-\x7F]", after[:25]):
            # English says "no" before the item (an English name inside Tamil, Hindi or Telugu keeps the "no" after it: "ஸ்ட்ரோக் எதுவும் கிடையாது"): in "high blood pressure and no diabetes" the "no" is about diabetes (phone try, 22 December)
            after = re.split(r"\b(?:and|or|but|with|also)\b|,", after, maxsplit=1, flags=re.I)[0]
            # and "no" after it starts the next item ("high blood pressure No kidney disease", 23 December); only "not / none / nil" stay with it
            after = after if re.match(r"\s*(?:(?:is|was|are)\s+)?(?:not|none|nil|negative|absent)\b", after, re.I) else ""
        first = re.search(f"(?P<no>{_NEG})|(?P<yes>{_PRESENT})", after, re.I)
        english_no = re.search(r"\b(?:no|not|never|denie[sd]|without|nil)\b(?:\s+\S+){0,3}\s*$", before, re.I)
        out.append("no" if (first and first.group("no")) or english_no else "yes")
    return out


# Symptoms by name. "Pain" alone is left to the picker: "வலி" is also in "வலி மருந்து" (painkiller) and in every named pain.
SYMPTOMS = {
    # not "breathing rate is 18", "சுவாச வேகம்", "साँस की गति", "శ్వాస రేటు": those name the reading
    "breathing difficulty": r"breath\w*\b(?!\s+(?:rate|sounds?))|dyspn\w*|மூச்சு|மூச்சி|சுவாச\S*(?!\s*வேக)|(?:साँस|सांस|सास)(?!\s*की\s*गति)|శ్వాస(?!\s*రేట)|ఆయాసం|ఊపిరి",
    "chest pain": r"chest\s*pain|நெஞ்சு\s*வலி|நெஞ்சுவலி|सीने\s*(?:में\s*)?\S*\s*दर्द|छाती\s*(?:में\s*)?दर्द|ఛాతీ\s*నొప్పి|ఛాతి\s*నొప్పి",
    # not "மயக்கத்துல இருக்காங்க" / "बेहोश हैं" (unconscious now): that is consciousness, not a symptom
    "dizzy": r"dizz\w*|faint\w*|தலை\s*சுத்\S*|மயக்கம்\s*(?:போட்|வந்|ஆகி)\S*|चक्कर|बेहोश\s*हो(?:कर|\s*ग\S*)|కళ్లు\s*తిరిగ\S*|తల\s*తిరుగు\S*|స్పృహ\s*తప్ప\S*",
    "sweating": r"sweat\w*|வேர்\S*|पसीन\S*|చెమట\S*",
    "vomiting": r"vomit\w*|வாந்தி|उल्टी|उलटी|वोमिट\S*|వాంతి\S*|వాంతల\S*|వాంతుల\S*",
    "bleeding": r"bleed\w*|ரத்தம்|இரத்த\S*|ப்ளீடிங்|खून|ब्लीडिंग|రక్తం|రక్త\s*స్రావం|బ్లీడింగ్",
    "fracture": r"fractur\w*|broken\s+bone|ஃப்ராக்ச\S*|எலும்பு\s*முறி\S*|फ्रैक्चर|हड्डी\s*टूट\S*|ఫ్రాక్చర్|ఎముక\s*విరి\S*",
    "swelling": r"swell\w*|swollen|வீக்கம்|सूजन|వాపు",
    "weakness on one side": r"weakness\s+on\s+one\s+side|one[-\s]sided\s+weakness|weakness\s+(?:on|of|in)\s+(?:the\s+|her\s+|his\s+)?(?:right|left)\s+side|(?:right|left)[-\s]sided\s+weakness|(?:வலது|இடது)\s*(?:பக்க\S*|கை|கால்)\S*\s*(?:\S+\s+)?(?:வீக்|weak|பலவீன|தளர்|வேக)\S*|(?:दाएँ|बाएँ|दायें|बायें|दाहिने)\s*(?:तरफ|हिस्से|हाथ|पैर)\S*\s*(?:में\s*)?कमज़?ोरी|(?:కుడి|ఎడమ)\s*(?:వైపు|చేయి|కాలు)\s*బలహీన\S*|paraly\w*|ஒரு\s*பக்க\S*\s*(?:வீக்|பலவீன|தளர்)\S*|एक\s*तरफ\S*\s*कमज़?ोरी|ఒక\s*వైపు\s*బలహీన\S*",
    "slurred speech": r"slurr\w*|பேச்சு\s*கு[ழள]ற\S*|ज़?ुबान\s*लड़खड़\S*|మాట\s*తడబడ\S*|మాట\s*ముద్ద\S*",  # not "बोलने में मुश्किल": short of breath
    "seizure": r"seiz\w*|\bfits\b|வலிப்பு(?!\s*நோய்)|फिट्स|[झज]टके\s*(?:आ|पड़)\S*|दौर[ाे]\s*(?:पड़|आ)\S*|ఫిట్స్\s*(?:వచ్చ|వస్త)\S*|మూర్ఛ\s*(?:వచ్చ|వస్త)\S*",
    "abdominal pain": r"abdominal\s*pain|stomach\s*pain|belly\s*pain|வயிறு\s*வலி|வயித்து\s*வலி|पेट\s*(?:में\s*)?दर्द|కడుపు\s*నొప్పి",
    "fever": r"fever|காய்ச்சல்|ஜுரம்|बुखार|జ్వరం",
    "headache": r"headache|தலைவலி|தலை\s*வலி|सिर\s*(?:में\s*)?दर्द|सिरदर्द|తలనొప్పి|తల\s*నొప్పి",
    "cough": r"cough\w*|இருமல்|खांसी|कांसी|खाँसी|దగ్గు",
    # "दायन पैर में तेज़ दर्द है": pain with the place it hurts
    "pain": r"(?:\b(?:leg|arm|back|hip|knee|shoulder|neck)\s+pain\b|\bin\s+pain\b|(?<!\S)(?:पेन|दर्द)\s+में\s+(?:है|हैं)|வலியில\S*|నొప్పితో|(?:पैर|टांग|हाथ|कमर|पीठ|घुटन|कंध|गर्दन)\S*\s+(?:में\s+)?(?:\S+\s+)?दर्द|"
            r"(?:கால்|கை|முதுகு|இடுப்பு|முட்டி|தோள்)\S*\s+வலி|(?:కాలు|కాళ్ళ|చేయి|చేతి|నడుము|వీపు|మోకాలు|భుజం)\S*\s+నొప్పి)",
}


def items_heard(text, table, shared=None):
    """(said to be there, said NOT to be there, said both ways) for one list, by the names in `table`."""
    yes, no, both = [], [], []
    for name in table:
        said = _said_about(name, table[name], text) + (_said_about(name, shared[name], text, shared=True) if shared and name in shared else [])
        if "yes" in said and "no" in said:
            both.append(name)
        elif "yes" in said:
            yes.append(name)
        elif "no" in said:
            no.append(name)
    return yes, no, both


def history_heard(text):
    return items_heard(text, HISTORY, SHARED)


# Narrower than the app's list for "given": its Tamil splint pattern also matches "ஸ்பிரேட்டரி" (respiratory) and "ஸ்பிரிட்"
SAID_INSTEAD = {"splint": r"\bsplint\w*|स्प्लि\S*|स्प\S*[रल]िंट\S*|ஸ்ப்?(?:ி)?ள[ிீ]?[னண]\S*|స్ప్లింట్\S*|స్ప\S*ల\S*ట్\S*"}


def treatments_heard(text):
    from app.utils.not_given import TREATMENTS, _state
    given, both = [], []
    for key, (_, said) in TREATMENTS.items():
        said = SAID_INSTEAD.get(key, said)
        state = _state(said + TREATMENT_EXTRA.get(key, ""), text)[0]
        (given if state == "yes" else both if state == "both" else []).append(key.lower())
    return given, both


# "Nothing" as the whole answer to "any past illness?" / "any allergies?"
NOTHING = re.compile(r"^\s*(?:\S+\s+){0,5}?(?:எதுவும்\s+இல்ல\S*|ஒன்னும்\s+இல்ல\S*|இல்ல\S*|கிடையாது|कुछ\s+(?:भी\s+)?नहीं|कोई\s+(?:भी\s+)?नहीं|नहीं|ఏమీ\s+లే(?:దు|వు)|లేదు|"
                     r"nothing|none|no(?:\s+\w+)?)(?:\s+(?:है|हैं))?\s*$", re.I)
# --- Matching words by sound ---
# The speech models write one word many ways ("பெனிசிலின்", "பென்சிலின்", "పెన్సిల్న్"). Rather than listing every spelling, a word
# is reduced to its consonants by sound (k, t, p, s, ...: voiced/voiceless, dental/retroflex and aspirated sounds fall together, vowels
# are dropped) and compared with the names the lists know. Only for list items (history, symptoms, treatments, allergies,
# consciousness), never for numbers: अठासी (88) and अट्ठाईस (28) have the same consonants.
_SOUND = {}
for letters, sound in (("कखगघक़ख़ग़கకఖగఘ", "k"), ("टठडढतथदधடதటఠడఢతథదధ", "t"), ("पफबभफ़பపఫబభ", "p"),
                       ("चछजझज़शषसசஜஸஷచఛజఝశషస", "s"), ("नणङञंँநனணஙஞనణఙఞంఁ", "n"), ("மमమ", "m"),
                       ("रரறరఱ", "r"), ("लळலளழలళ", "l"), ("वவవ", "v")):
    for ch in letters:
        _SOUND[ch] = sound


def sound_of(word):
    """"பென்சிலின்" -> "pnsln", "penicillin" -> "pnsln"."""
    w = word.lower()
    if re.search(r"[a-z]", w):
        for a, b in (("ph", "p"), ("th", "t"), ("sh", "s"), ("ch", "s"), ("ck", "k"), ("x", "ks"), ("q", "k")):
            w = w.replace(a, b)
        w = re.sub(r"c(?=[eiy])", "s", w)  # "penicillin"
        w = "".join({"b": "p", "f": "p", "d": "t", "g": "k", "c": "k", "j": "s", "z": "s", "w": "v"}.get(c, c) for c in w if c in "bcdfgjklmnprstvwz")
    else:
        w = unicodedata.normalize("NFD", w).replace("ड\u093c", "र").replace("ढ\u093c", "र")  # ड़, ढ़ sound like r
        w = "".join(_SOUND.get(c, "") for c in w)
    return re.sub(r"(.)\1+", r"\1", w)


# The name each list knows (spelled so the word lists above match it) and some of the ways it is said
SOUND_WORDS = {
    "diabetes": "diabetes diabetic டயாபடிஸ் டயபெடிக் डायबिटीज डायबिटिक డయాబెటిస్ డయాబెటిక్",
    "hypertension": "hypertension ஹைப்பர்டென்ஷன் हाइपरटेंशन హైపర్‌టెన్షన్",
    "asthma": "asthma ஆஸ்துமா ஆஸ்த்மா अस्थमा ఆస్తమా", "stroke": "stroke ஸ்ட்ரோக் स्ट्रोक స్ట్రోక్", "epilepsy": "epilepsy எபிலெப்ஸி एपिलेप्सी ఎపిలెప్సీ",
    "kidney": "kidney கிட்னி किडनी కిడ్నీ", "thyroid": "thyroid தைராய்டு थायराइड థైరాయిడ్",
    "vomiting": "vomiting வாமிட்டிங் वोमिटिंग వామిటింగ్", "seizure": "seizure சீஷர் सीज़र", "fracture": "fracture ஃப்ராக்சர் फ्रैक्चर ఫ్రాక్చర్",
    "bleeding": "bleeding ப்ளீடிங் ब्लीडिंग బ్లీడింగ్", "swelling": "swelling ஸ்வெல்லிங் स्वेलिंग", "fever": "fever ஃபீவர் फीवर ఫీవర్",
    "oxygen": "oxygen ஆக்சிஜன் ऑक्सीजन ఆక్సిజన్", "aspirin": "aspirin ஆஸ்பிரின் एस्पिरिन ఆస్పిరిన్", "nebulizer": "nebulizer நெபுலைசர் नेबुलाइज़र నెబులైజర్",
    "painkiller": "painkiller பெயின்கில்லர் पेनकिलर పెయిన్‌కిల్లర్", "bandage": "bandage பேண்டேஜ் बैंडेज బ్యాండేజ్", "dressing": "dressing டிரெஸ்ஸிங் ड्रेसिंग డ్రెస్సింగ్",
    "splint": "splint ஸ்ப்ளின்ட் स्प्लिंट స్ప్లింట్", "dextrose": "dextrose டெக்ஸ்ட்ரோஸ் डेक्सट्रोज़ డెక్స్ట్రోస్",  # not "glucose": it also names the sugar reading
    "adrenaline": "adrenaline அட்ரினலின் एड्रेनालिन అడ్రినలిన్", "saline": "saline சலைன் सलाइन సెలైన్",
    "penicillin": "penicillin பெனிசிலின் पेनिसिलिन పెనిసిలిన్", "conscious": "conscious கான்ஷியஸ் कॉन्शियस కాన్షియస్", "confused": "confused கன்ஃப்யூஸ்ட் कन्फ्यूज़्ड కన్ఫ్యూజ్డ్", "drowsy": "drowsy ட்ரௌசி ड्राउज़ी డ్రౌజీ",
    "unresponsive": "unresponsive அன்ரெஸ்பான்சிவ் अनरिस्पॉन्सिव",
}
_BY_SOUND = {}
for name, said in SOUND_WORDS.items():
    for w in said.split():
        if len(sound_of(w)) >= 4:
            _BY_SOUND.setdefault(sound_of(w), name)


def by_sound(text):
    """The text with each word that sounds like a known name replaced by that name ("டியாபட்டிக்" -> "diabetes"). Other words stay."""
    from app.utils.number_words import _TABLE, _fold
    # number words keep their place: "पैंतीस" (35) sounds like "bandage"
    return " ".join(_BY_SOUND.get(sound_of(w), w) if len(sound_of(w)) >= 4 and not _TABLE.get(_fold(w)) else w for w in text.split())


# Consciousness in the three languages, read here so the sound matching above helps it too
CONSCIOUS = {
    "alert": (r"\balert\b|\bconscious\b|\btalking\b|சுயநினைவோட|பேசு(?:றா|கிறா|றாங்க|கிறாங்க|றாரு|கிறாரு|றார்|கிறார்)\S*|பேசிட்டு|(?:முழிச்|முடிச்)\S*\s*(?:தான்\s*)?இருக்\S*|"
              r"होश\s*में|बात\s*कर\s*(?:रहे|रही|रहा)|అలర్ట్|స్పృహలో|మాట్లాడుతున్నా(?:రు|డు)|మాట్లాడుతోంది|మెలకువగా"),
    "confused": r"\bconfused\b|குழப்ப\S*|उलझ\S*|भ्रम|गंदरगोल|గందరగోళ\S*",
    # "குரல் கொடுத்தா கண்ணு திறக்குறாரு" (opens the eyes when called) is waking to voice (phone try, 22 December)
    "drowsy": r"\bdrowsy\b|(?:देने|बुलाने)\s*पर\s*(?:ही\s*)?आ\S*\s*खोल\S*|(?<!\S)ही\s*आ\S*\s*खोल\S*|\b(?:wakes?|respond\w*|opens?\s+(?:his|her|the)?\s*eyes?)\s+(?:only\s+)?to\s+voice|குரல்\s*கொடுத்தா\S*|கண்ணு?\s*(?:திற|துற)\S*|கூப்பிட்டா\S*|தூக்கக்கலக்க\S*|आवाज़?\s*देने|पुकार\S*|పిలిస్తే\S*|మత్తుగా",
    "pinch": r"\bpinch\w*|கிள்ளின\S*|चुटकी|चिक[ोौु]ट\S*|दर्द\s*देने|గిల్లితే",
    "unresponsive": r"\bunresponsive\b|பதிலே\s*இல்ல\S*|ரெஸ்பான்ஸ்\S*\s*இல்ல\S*|बेहोश\S*|कोई\s*जवाब\s*नहीं|స్పందన\s*లేదు|స్పృహ\s*లేదు",
}


def conscious_heard(text):
    found = [k for k, p in CONSCIOUS.items() if re.search(p, text, re.I)]
    # "unconscious" is not alert; "குழப்பமா பேசுறாங்க" (talking, but confused) is confused
    return [k for k in found if not (k == "alert" and any(x in found for x in ("unresponsive", "confused", "drowsy", "pinch")))]


MINUTES = re.compile(r"\s*(?:\bminutes?\b|\bmins?\b|நிமி\S*|மின[ிு]ட்\S*|మినిట్\S*|मिनट\S*|मिनिट\S*|నిమిష\S*)", re.I)
HOURS = re.compile(r"\s*(?:\bhours?\b|\bhrs?\b|மணி(?:\s*நேர\S*)?|घंट\S*|గంట\S*)", re.I)


def answer(name, text, language):
    """What a spoken answer says about one detail. Numbers come back like `read`; treatments as given / not given."""
    from app.utils.not_given import TREATMENTS, _state
    text = text.strip()
    if not text:
        return {"heard": "", "options": [], "ask": True, "note": "Nothing was heard."}
    if REPEAT.search(text):
        return {"heard": text, "repeat": True}
    if SKIP.search(text):
        return {"heard": text, "skip": True}
    if name in ASKED_AS:
        said, asked = text, ASKED_AS[name]
        if name == "eta_minutes":  # "பத்து நிமிஷம்": the template already says minutes
            said = MINUTES.sub(" ", text)
        elif name == "symptom_onset" and (MINUTES.search(text) or HOURS.search(text)):
            said = MINUTES.sub(" minutes", HOURS.sub(" hours", text))
            asked = "{} ago"
        f = read([asked.format(said)], language, answering=True)["fields"][name]
        from app.utils.number_words import _TABLE, _fold
        numbers = re.findall(r"(?<![\d/])\d{1,3}(?![\d/])", convert_numbers(prepare(text, language))[0])
        if name != "vitals.blood_pressure" and len(numbers) >= 2 and all(numbers[-1].endswith(x) or numbers[-1].startswith(x) for x in numbers[:-1]):
            # "இருபது நூத்தி இருபது": the start was cut, so it was said again; the last one is the whole number (23 December)
            numbers = numbers[-1:]
            f = read([asked.format(numbers[0])], language, answering=True)["fields"][name]
        if not f["options"] and name != "vitals.blood_pressure" and len(numbers) == 1 and asked == ASKED_AS[name]:
            # "எட்டு நிமிஷத்துல வந்துருவோம்", "सपो तो नाइनेटी आइट": one number among other words; the question already says what it is
            f = read([asked.format(numbers[0])], language, answering=True)["fields"][name]
        short = re.search(r"(\d{2,3})\s*(?:/|by|बाय|बाई|बई|பை|பி|బై)\s*(\S+)", convert_numbers(prepare(text, language))[0], re.I)
        unit = (int(short.group(2)) if short.group(2).isdigit() else (_TABLE.get(_fold(short.group(2))) or (0, 0))[1]) if short else 0
        if not f["options"] and name == "vitals.blood_pressure" and short and 4 <= unit <= 9:
            # "ओन त्वेंटी आइट बाय आइट": "eighty" heard as "eight". Offered as a question, never filled
            return {"heard": text, "options": [f"{short.group(1)}/{unit * 10}"], "ask": True,
                    "note": f"Heard \"by {short.group(2)}\": did you mean {unit * 10}? Please check."}
        if not f["options"] and name == "vitals.blood_pressure":
            # "एक सौ बासठ", "एक सौ बाईसत" for "एक सौ बाय साठ": "by" and the number heard as one word (23 December). Offered, never filled
            said = prepare(text, language)
            for m in re.finditer(r"(?<!\S)(?:बाय|बाई|बई|बै|बा)(\S{2,})", said):
                rest = m.group(1).lstrip("ईइ")
                for w in dict.fromkeys((rest, rest[:1] + "ा" + rest[1:], (rest[:1] + "ा" + rest[1:]).replace("त", "ठ"))):
                    if not _TABLE.get(_fold(w)):
                        continue
                    g = read([ASKED_AS[name].format(said[:m.start()] + "बाय " + w + said[m.end():])], language, answering=True)["fields"][name]
                    if len(g["options"]) == 1 and not _unusual(name, g["options"][0]):
                        return {"heard": text, "options": g["options"], "ask": True, "note": f"Heard \"{m.group(0)}\": did you mean \"by {w}\"? Please check."}
        words = [_TABLE.get(_fold(w)) for w in text.split()]
        if not f["options"] and 2 <= len(words) <= 3 and all(w and w[0] == "unit" for w in words):
            # "ஒன் ஒன் டூ": said digit by digit, 112. Offered, never filled by itself
            return {"heard": text, "options": [int("".join(str(w[1]) for w in words))], "ask": True, "note": "Said digit by digit. Please check."}
        if not f["options"]:
            f.update(ask=True, note="Not understood. Please type it.")
        return {"heard": text, **f}
    if name == "allergies" and re.search(r"\bno[nt]?e?\s+(?:known\s+)?drug\s+all|\bnkda\b|\bno\s+known\s+allerg", text, re.I):
        return {"heard": text, "none": True}  # "Non drug allgies" (phone try, 22 December): "no known drug allergies"
    if name == "chief_complaint":
        said = by_sound(convert_numbers(prepare(text, language))[0])
        words = chief_heard(said)
        fell = "Fall" in words and (re.search(FAINTED, said, re.I) or re.search(SUDDEN, said, re.I) and not re.search(HEIGHT, said, re.I))
        if fell:  # "సడన్గా కిందపడ్డాడు" (suddenly fell): a fall, or fainting? The paramedic says
            return {"heard": text, "words": ["Fall", "Unconscious or fainted"], "ask": True}
        return {"heard": text, "words": words, "ask": len(words) != 1}
    if name == "vitals.consciousness":
        return {"heard": text, "levels": conscious_heard(by_sound(prepare(text, language)))}
    if name in ("medical_history", "allergies") and NOTHING.match(text) and not items_heard(text, HISTORY, SHARED)[0]:
        return {"heard": text, "none": True}
    if name in ("symptoms", "interventions") and NOTHING.match(text) and not items_heard(text, SYMPTOMS)[0] and not treatments_heard(text)[0]:
        return {"heard": text, "skip": True}  # "nothing given", "कुछ नहीं": left empty as "Not said"
    if name in ("medical_history", "symptoms"):
        # asked about past illness, "BP" and "sugar" can only mean the illness: "आईबीपी और शुगर भी नहीं है" (phone try, 22 December)
        asked_history = {k: v + ("|" + SHARED[k] if k in SHARED else "") for k, v in HISTORY.items()}
        yes, no, _ = items_heard(by_sound(convert_numbers(prepare(text, language))[0]), asked_history if name == "medical_history" else SYMPTOMS, None if name == "medical_history" else SHARED)
        return {"heard": text, "yes": yes, "no": no}
    if name == "interventions":
        given, not_given = [], []
        heard = by_sound(text)
        for key, (_, said) in TREATMENTS.items():
            state = _state(SAID_INSTEAD.get(key, said) + TREATMENT_EXTRA.get(key, ""), heard)[0]
            if state in ("yes", "both"):
                given.append(key.lower())
            if state in ("no", "both"):
                not_given.append(key.lower())
        return {"heard": text, "given": given, "not_given": not_given}
    return {"heard": text}  # the other lists are read on the phone with the list picker


def answer_json(name, text, language):
    return json.dumps(answer(name, text, language), ensure_ascii=False)


# --- The read-back: the phone reads every detail aloud, and the paramedic says "correct" or names what is wrong ---
# The speech model sometimes clearly hears another number (ETA 9 as 30, age 28 as 88, BP 95/60 as 97/60 on the test set of
# 22 December). Nothing in the words shows it, so the paramedic hears every value once before the handover is confirmed.
DETAIL_WORDS = {
    "vitals.blood_pressure": r"\bb\.?\s?p\b|blood\s*pressure|(?<!\S)(?:பிபி|பி\s*பி|ப்ப|பீபீ|बीपी|बी\s*पी|ब्प|బీపీ|బిపి|బీ\s*పీ)\S{0,4}(?!\S)|பிரஷர்|प्रेशर|ప్రెజర్",
    "vitals.pulse": r"pulse|heart\s*rate|பல்ஸ்|புல்ஸ்|பல்\s|नब्ज़?|पल्स|పల్స్|నాడి",
    "vitals.spo2": r"\bs\.?\s?p\.?\s?o|oxygen\s*(?:level|saturation)|saturation|எஸ்\s*பி|ஸ்போ|ஸ்பியோ|எஸ்பியோ|एस\s*पी|एसपीओ|स्पो|ఎస్\s*పీ|ఎస్పి|స్పో|సాచురేషన్",
    "vitals.blood_glucose": r"sugar|glucose|சுகர்|சுக்கர்|சர்க்கரை|शुगर|शक्कर|ग्लूकोज़?|షుగర్|చక్కెర|గ్లూకోజ్",
    "vitals.respiratory_rate": r"breathing\s*rate|respirat\w*|resp\s*rate|மூச்சு\s*வேக\S*|ரெஸ்பிரேட்டரி|ரெஸ்பிரே\S*|साँस\s*की\s*गति|सांस\s*की\s*गति|रेस्पि\S*|శ్వాస\s*రేట\S*|రెస్పి\S*",
    "vitals.temperature": r"temperature|fever|டெம்பரேச்சர்|காய்ச்சல்|टेम्प\S*|बुखार|టెంపరేచర్|జ్వరం",
    "vitals.gcs": r"\bg\.?\s?c\.?\s?s\b|ஜிசிஎஸ்|जीसीएस|జీసీఎస్",
    "patient.age": r"\bage\b|years?\s*old|வயசு|வயது|उम्र|उमर|వయసు|వయస్సు",
    "eta_minutes": r"\barriv\w*|\breach\w*|\beta\b|வந்துருவோம்|வந்திருவோம்|வருவோம்|ரீச்|पहुँच\S*|पहुंच\S*|चेरु|చేరు\S*|రీచ్",
    "symptom_onset": r"\bago\b|started|onset|முன்னாடி|முன்பு|ஆரம்பி\S*|पहले|शुरू|క్రితం|మొదలై\S*",
    "chief_complaint": r"main\s*problem|complaint|முக்கிய\s*பிரச்சனை|मुख्य\s*समस्या|ముఖ్య\S*\s*సమస్య",
    "vitals.consciousness": r"conscious\w*|alert|response|சுயநினைவு|ரெஸ்பான்ஸ்|होश|జవాబ|స్పృహ|స్పందన",
    "allergies": r"allerg\w*|அலர்ஜி|அலெர்ஜி|एलर्जी|अलर्जी|అలర్జీ|అలెర్జీ",
    "medical_history": r"history|ஹிஸ்ட்ரி|நோய்|बीमारी|हिस्ट्री|జబ్బు|హిస్టరీ",
    "interventions": r"treatment|ட்ரீட்மெண்ட்|சிகிச்சை|इलाज|ट्रीटमेंट|ట్రీట్మెంట్|చికిత్స",
    "patient.sex": r"\bsex\b|gender|\b(?:fe)?male\b|ஆணா|பெண்ணா|पुरुष|महिला|మగ|ఆడ",
    "symptoms": r"symptom\w*|அறிகுறி\S*|लक्षण|లక్షణ\S*",
}
YES = (r"\b(?:yes|yeah|yep|correct|right|okay|ok|confirm\w*|fine|all\s+good)\b|சரி|ஆமா|ஆம்|கரெக்ட்|ஓகே|ரைட்|ஓக்கே|"
       r"(?<!\S)(?:हाँ|हां|हा|जी|सही|ठीक|करेक्ट|ओके)(?!\S)|అవును|ఔను|సరే|సరి|కరెక్ట్|ఓకే|రైట్")
NO = (r"\b(?:no|not|wrong|change|incorrect|mistake)\b|இல்ல|தப்பு|தவறு|மாத்த\S*|மாற்ற\S*|"
      r"(?<!\S)(?:नहीं|नही|ना|गलत|ग़लत|बदल\S*)(?!\S)|లేదు|కాదు|తప్పు|మార్చ\S*")


def confirm(text, language):
    """The paramedic's reply to the read-back: {"yes"}, {"no"}, or {"field", "result"} for a detail named, with its new value if one was said."""
    said = text.strip()
    if not said:
        return {"heard": ""}
    if REPEAT.search(said):
        return {"heard": said, "repeat": True}
    names = [n for n, p in DETAIL_WORDS.items() if re.search(p, said, re.I)]
    if len(names) == 1:
        name = names[0]
        rest = re.sub(DETAIL_WORDS[name], " ", said, flags=re.I)
        rest = re.sub(NO, " ", rest, flags=re.I).strip(" ,.")
        has_value = bool(re.search(r"\d", convert_numbers(prepare(rest, language))[0])) if name in ASKED_AS else bool(rest.strip())
        return {"heard": said, "field": name, "result": answer(name, rest, language) if has_value else None}
    if len(names) > 1:
        return {"heard": said, "fields": names}  # two details named: one at a time
    if re.search(NO, said, re.I):
        return {"heard": said, "no": True}
    if re.search(YES, said, re.I):
        return {"heard": said, "yes": True}
    return {"heard": said}


def confirm_json(text, language):
    return json.dumps(confirm(text, language), ensure_ascii=False)
