"""Research only: hear a Tamil recording three times, cut into pieces of 8, 12 and 20 s, and compare the numbers.

    python prototype/three_listens.py GH_TEST_005 GH_TEST_006 ...     # uses the saved texts in test_results/indicconformer/

All three agree -> shown, still to be confirmed like every Tamil number. Anything else -> a question, with every value heard.
A value is never chosen by majority: two cuts can make the same mistake.
"""
import json
import re
import sys

import compare_indicconformer as c
from app.utils.fact_check import check_extraction
from spellings import normalise

CUTS = (8, 12, 20)
NUMBERS = ("patient.age", "symptom_onset", "vitals.blood_pressure", "vitals.pulse", "vitals.respiratory_rate", "vitals.spo2", "vitals.blood_glucose", "eta_minutes")
# Number spellings of this model that the app's list lacks. spellings.py stays as it was for GH_TEST_013.
MORE = ((r"இருபத்தஞ்ச[ிு]", "இருபத்தி அஞ்சு"), (r"இர\s*நூ(?=[தற])", "இருநூ"), (r"பனிரெண்டு", "பன்னெண்டு"), (r"குளுகோஸ்", "குளுக்கோஸ்"),
        (r"நைன்ட்டி", "நைன்டி"), (r"ட்வெண்ட்டி|டுவெண்ட்டி|டுவெண்டி", "டுவென்ட்டி"))


def prepare(text: str) -> str:
    text = normalise(text)
    for pattern, word in MORE:
        text = re.sub(pattern, word, text)
    return text


def number(value):
    m = re.match(r"(\d+) minutes? ago", str(value))
    return int(m.group(1)) if m else value


def compare(texts: list[str]) -> dict[str, dict]:
    reads = [check_extraction({}, prepare(t))[1] for t in texts]
    out = {}
    for name in NUMBERS:
        heard = [[number(x) for x in ([r[name].value] if r[name].value is not None else r[name].alternatives)] for r in reads]
        options = list(dict.fromkeys(x for h in heard for x in h))
        if not options:
            out[name] = {"result": "not heard", "options": []}
        elif len(options) == 1 and all(heard):
            out[name] = {"result": "agree", "options": options}
        else:
            out[name] = {"result": "ask", "options": options}
    return out


# What was spoken. 013: SpO2 as both models heard it (94, sorry, 98); the speaker has not confirmed it.
TRUTH = {
    "GH_TEST_005": (43, 32, "104/86", 102, 19, 94, 46, 16), "GH_TEST_006": (28, 20, "118/74", 124, 26, 97, None, 8),
    "GH_TEST_010": (52, 30, "160/95", 108, None, 95, 210, 15), "GH_TEST_012": (67, 50, "186/104", 88, 18, 96, 134, 12),
    "GH_TEST_013": (36, 25, "94/58", 132, 28, 98, 112, 9)}


def main() -> None:
    total = {"right": 0, "asked, right one offered": 0, "asked, right one missing": 0, "not heard": 0, "WRONG, NOT ASKED": 0}
    one = dict(total)
    results = {}
    for name in sys.argv[1:] or TRUTH:
        saved = json.loads((c.HERE / "test_results" / "indicconformer" / f"{name}.json").read_text(encoding="utf-8"))
        texts = [saved[f"indicconformer_{s}s"]["text"] for s in CUTS]
        ms = sum(saved[f"indicconformer_{s}s"]["ms"] for s in CUTS)
        got = compare(texts)
        single = compare([texts[1]])
        results[name] = {"ms": ms, "fields": got}
        print(f"\n{name}: three listens {ms / 1000:.1f} s")
        for field, want in zip(NUMBERS, TRUTH[name]):
            for score, r in ((total, got[field]), (one, single[field])):
                if r["result"] == "agree":
                    key = "right" if r["options"] == [want] else "WRONG, NOT ASKED"
                elif r["result"] == "ask":
                    key = "asked, right one offered" if want in r["options"] else "asked, right one missing"
                elif want is None:
                    continue
                else:
                    key = "not heard"
                score[key] += 1
                if score is total:
                    print(f"   {field:26} spoken {want!s:8} {r['result']:10} {r['options']}  {'' if key == 'right' else key}")
    print("\nThree listens:", total, "\nOnly 12 s:    ", one)
    (c.HERE / "test_results" / "indicconformer" / "three_listens.json").write_text(json.dumps({"fields": results, "three": total, "only_12s": one}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
