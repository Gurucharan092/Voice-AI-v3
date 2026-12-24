"""Made-up ambulance handovers in Tamil, Hindi, Telugu and English, with their tap-list answers, for training the list picker.
No real patients. The 25 real test transcripts are not used here.

    python research/independent_voice_agent/round2/gen.py 6000     -> round2/train.jsonl, round2/sample_for_checking.md
"""
import json
import random
import sys
from pathlib import Path

from banks import (AWAKE, ALLERGIC, ALLERGY, DONE, ETA, FILLER, GAVE, GOES_WITH, HAS, HISTORY, INTRO, NO_ALLERGY, NONE_HISTORY, NOT, NOT_GIVEN, NOT_PUT,
                   ONSET, PATIENT, PUT, PUT_ON, SAID, SAME_SYMPTOM, SEX, TREAT, VITALS)
from lists import LISTS

HERE = Path(__file__).resolve().parent
LANGS = ("ta", "hi", "te", "en")

# --- numbers in words, as people say them ---
EN_U = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
EN_T = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty", 6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}
HI = ("शून्य एक दो तीन चार पांच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस "
      "अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस "
      "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ "
      "अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी "
      "सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
TA_U = ["", "ஒன்னு", "ரெண்டு", "மூணு", "நாலு", "அஞ்சு", "ஆறு", "ஏழு", "எட்டு", "ஒம்பது"]
TA_TEEN = ["பத்து", "பதினொன்னு", "பன்னெண்டு", "பதிமூணு", "பதினாலு", "பதினஞ்சு", "பதினாறு", "பதினேழு", "பதினெட்டு", "பத்தொம்பது"]
TA_TENS = {2: ("இருபது", "இருபத்தி"), 3: ("முப்பது", "முப்பத்தி"), 4: ("நாற்பது", "நாற்பத்தி"), 5: ("ஐம்பது", "ஐம்பத்தி"), 6: ("அறுபது", "அறுபத்தி"),
           7: ("எழுபது", "எழுபத்தி"), 8: ("எண்பது", "எண்பத்தி"), 9: ("தொண்ணூறு", "தொண்ணூற்றி")}
TE_U = ["", "ఒకటి", "రెండు", "మూడు", "నాలుగు", "ఐదు", "ఆరు", "ఏడు", "ఎనిమిది", "తొమ్మిది"]
TE_TEEN = ["పది", "పదకొండు", "పన్నెండు", "పదమూడు", "పద్నాలుగు", "పదిహేను", "పదహారు", "పదిహేడు", "పద్దెనిమిది", "పంతొమ్మిది"]
TE_TENS = {2: "ఇరవై", 3: "ముప్పై", 4: "నలభై", 5: "యాభై", 6: "అరవై", 7: "డెబ్బై", 8: "ఎనభై", 9: "తొంభై"}


def words(n, lang, r):
    if lang == "en":
        if r.random() < 0.3:
            return str(n)
        h, rest = divmod(n, 100)
        low = EN_U[rest] if rest < 20 else EN_T[rest // 10] + ("" if rest % 10 == 0 else " " + EN_U[rest % 10])
        return (f"{EN_U[h]} hundred" + ("" if rest == 0 else " " + low)) if h else low
    h, rest = divmod(n, 100)
    if lang == "hi":
        return ((f"{HI[h]} सौ" + (" " + HI[rest] if rest else "")) if h else HI[rest])
    if lang == "ta":
        low = "" if rest == 0 else TA_U[rest] if rest < 10 else TA_TEEN[rest - 10] if rest < 20 else (
            TA_TENS[rest // 10][0] if rest % 10 == 0 else f"{TA_TENS[rest // 10][1]} {TA_U[rest % 10]}")
        if not h:
            return low
        return (["", "நூறு", "இருநூறு", "முன்னூறு"][h] if not rest else ["", "நூற்றி", "இருநூற்றி", "முன்னூற்றி"][h] + " " + low)
    low = "" if rest == 0 else TE_U[rest] if rest < 10 else TE_TEEN[rest - 10] if rest < 20 else (
        TE_TENS[rest // 10] if rest % 10 == 0 else f"{TE_TENS[rest // 10]} {TE_U[rest % 10]}")
    if not h:
        return low
    return ("వంద" if not rest else "నూట " + low) if h == 1 else f"{TE_U[h]} వందల" + (" " + low if rest else "")


def pick(r, d, lang):
    return r.choice(d[lang])


def noise(text, lang, r):
    """What the speech models do: a letter lost or doubled, a word started twice, a word missing."""
    out = []
    for w in text.split():
        x = r.random()
        if x < 0.03 and len(w) > 3:
            i = r.randrange(1, len(w) - 1)
            w = w[:i] + w[i + 1:]
        elif x < 0.05 and len(w) > 2:
            out.append(w[:2])
        elif x < 0.06:
            continue
        out.append(w)
    return " ".join(out)


def handover(r, lang):
    ticks = {f: set() for f in LISTS}
    parts = [pick(r, INTRO, lang)]
    sex = r.choice("MF")
    chief = r.choice(LISTS["chief_complaint"])
    if chief == "Pregnancy":
        sex = "F"
    age = r.randint(20, 42) if chief == "Pregnancy" else r.randint(18, 90)  # adults only
    parts.append(PATIENT[lang].format(age=words(age, lang, r), sex=SEX[lang][sex], of="की" if sex == "F" else "के"))
    parts.append(ONSET[lang].format(n=words(r.choice([5, 10, 15, 20, 25, 30, 40, 45, 50, 60]), lang, r)) + " " + pick(r, SAID[chief], lang))
    ticks["chief_complaint"].add(chief)
    if chief in SAME_SYMPTOM:
        ticks["symptoms"].add(chief)
    if chief == "Stroke signs":
        ticks["symptoms"] |= {"Weakness on one side", "Slurred speech"}
    options = GOES_WITH[chief] if r.random() < 0.5 else [x for x in SAID if x not in LISTS["chief_complaint"] or x in LISTS["symptoms"]]
    options = [x for x in options if x in LISTS["symptoms"]]
    for s in r.sample(options, k=r.randint(0, min(2, len(options)))):
        parts.append(pick(r, SAID[s], lang))
        ticks["symptoms"].add(s)
    # history: some, none, not talked about, or the "no diabetes" trap
    x = r.random()
    if x < 0.45:
        for h in r.sample(list(HISTORY), k=r.randint(1, 2)):
            if h == "Pregnant" and (sex == "M" or age > 45):
                continue
            parts.append(pick(r, HAS, lang).format(x=pick(r, HISTORY[h], lang)))
            ticks["medical_history"].add(h)
    elif x < 0.6:
        parts.append(pick(r, NONE_HISTORY, lang))
        ticks["medical_history"].add("None known")
    if r.random() < 0.2:
        h = r.choice([h for h in HISTORY if h not in ticks["medical_history"] and h != "Pregnant"])
        parts.append(pick(r, NOT, lang).format(x=pick(r, HISTORY[h], lang)))
    # allergies
    x = r.random()
    if x < 0.4:
        parts.append(pick(r, NO_ALLERGY, lang))
        ticks["allergies"].add("None known")
    elif x < 0.65:
        a = r.choice(list(ALLERGY))
        parts.append(pick(r, ALLERGIC, lang).format(x=pick(r, ALLERGY[a], lang)))
        ticks["allergies"].add(a)
    # how awake
    if r.random() < 0.8:
        c = r.choices(list(AWAKE), weights=[5, 2, 2, 1, 1])[0]
        parts.append(pick(r, AWAKE[c], lang))
        ticks["consciousness"].add(c)
    # vitals, sometimes corrected with "sorry"
    v = VITALS[lang]
    sys_bp = r.randint(80, 190)
    vit = [v["bp"].format(a=words(sys_bp, lang, r), b=words(r.randint(50, min(sys_bp - 20, 110)), lang, r))]
    p1, p2 = r.randint(50, 150), r.randint(50, 150)
    vit.append(v["pulse"].format(a=words(p1, lang, r)) + (f" {v['sorry']} {words(p2, lang, r)}" if r.random() < 0.2 else ""))
    vit.append(v["spo2"].format(a=words(r.randint(82, 100), lang, r)))
    if r.random() < 0.6:
        vit.append(v["sugar"].format(a=words(r.randint(40, 380), lang, r)))
    r.shuffle(vit)
    parts += vit
    # treatment: given, and sometimes one NOT given (never ticked)
    fit = {"Breathing difficulty": ["Oxygen", "Nebuliser"], "Chest pain": ["Aspirin", "Oxygen", "IV line"], "Allergic reaction": ["Adrenaline", "Oxygen", "IV line"],
           "Fall": ["Splint", "Bandage", "Neck collar", "Painkiller (tablet or injection)"], "Road accident": ["Neck collar", "Splint", "Bandage", "IV fluids", "IV line"],
           "Bleeding": ["Bandage", "IV fluids", "IV line"], "Low or high sugar": ["Glucose or dextrose", "IV line"], "Burns": ["Bandage", "IV fluids", "Painkiller (tablet or injection)"],
           "Unconscious or fainted": ["Oxygen", "IV line", "CPR", "Glucose or dextrose"], "Poisoning or overdose": ["Oxygen", "IV line", "IV fluids"]}
    pool = (fit.get(chief, []) if r.random() < 0.4 else []) + r.sample(list(TREAT), k=3)
    pool = [t for t in dict.fromkeys(pool) if not (t == "Aspirin" and "Aspirin" in ticks["allergies"])]
    given = r.sample(pool, k=r.randint(0, min(3, len(pool))))
    for t in given:
        parts.append(pick(r, DONE if t == "CPR" else PUT if t in PUT_ON else GAVE, lang).format(x=pick(r, TREAT[t], lang)))
        ticks["interventions"].add(t)
    if r.random() < 0.3:
        t = r.choice([t for t in TREAT if t not in given])
        parts.append(pick(r, NOT_PUT if t in PUT_ON else NOT_GIVEN, lang).format(x=pick(r, TREAT[t], lang)))
    if r.random() < 0.85:
        parts.append(ETA[lang].format(n=words(r.randint(3, 25), lang, r)))
    # spoken order varies a little; fillers between
    head, body = parts[:3], parts[3:]
    if r.random() < 0.3:
        r.shuffle(body)
    text = " ".join(p for p in head + [w for b in body for w in ([b] + ([pick(r, FILLER, lang)] if r.random() < 0.2 else []))] if p)
    return {"language": lang, "text": noise(text, lang, r), "ticks": {k: sorted(v) for k, v in ticks.items()}}


def main(n=6000, seed=20261221):
    r = random.Random(seed)
    rows = [handover(r, LANGS[i % 4]) for i in range(n)]
    (HERE / "train.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    lines = ["# Made-up training handovers: please check that they sound natural",
             "Mark any sentence that a paramedic would never say, or that is wrong in your language. The answers (ticks) are what the model must learn.", ""]
    for lang, name in (("ta", "Tamil"), ("hi", "Hindi"), ("te", "Telugu"), ("en", "English")):
        lines += [f"## {name}", ""]
        for i, x in enumerate([x for x in rows if x["language"] == lang][:8], 1):
            lines += [f"{i}. {x['text']}", f"   Ticks: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in x["ticks"].items() if v), ""]
    (HERE / "sample_for_checking.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{n} handovers written to train.jsonl; sample_for_checking.md has 8 per language")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 6000)
