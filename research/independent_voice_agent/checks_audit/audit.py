"""Audit of the app's own checks (numbers, "sorry" corrections, "not given") in every language we have recordings for.
Research only; reads the app's code, changes nothing.

    backend/.venv/bin/python research/independent_voice_agent/checks_audit/audit.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(HERE.parent / "phone_test" / "rules"), str(HERE.parent / "prototype")]
from phone_rules import read  # noqa: E402
from app.utils.not_given import not_given  # noqa: E402

IC = HERE.parent / "test_results" / "indicconformer"
CASES = {c["id"]: c for c in json.loads((HERE.parent / "llm_test" / "cases_all.json").read_text(encoding="utf-8"))["cases"]}
OLD = {c["id"]: c for c in json.loads((HERE.parent / "llm_test" / "cases.json").read_text(encoding="utf-8"))["cases"]}
NEW = json.loads((IC / "HI_TE_2026-12-20_texts.json").read_text(encoding="utf-8"))


def ic(name):
    d = json.loads((IC / f"{name}.json").read_text(encoding="utf-8"))
    return [d["indicconformer_12s"]["text"], d["indicconformer_20s"]["text"]]


F = {"age": "patient.age", "onset": "symptom_onset", "bp": "vitals.blood_pressure", "pulse": "vitals.pulse", "rr": "vitals.respiratory_rate",
     "spo2": "vitals.spo2", "sugar": "vitals.blood_glucose", "eta": "eta_minutes"}


def n(age, onset, bp, pulse, spo2, eta, rr=None, sugar=None):
    return {"age": age, "onset": onset, "bp": bp, "pulse": pulse, "rr": rr, "spo2": spo2, "sugar": sugar, "eta": eta}


# (id, language, listens, true numbers, treatments said NOT given). Numbers are what was spoken (scripts / what the speaker typed).
RUNS = [
    ("ta free_1_asthma", "ta", [OLD["free_1_asthma"]["text"]], n(65, 15, "140/90", 125, 88, 8, sugar=130), []),
    ("ta free_2_abdomen", "ta", [OLD["free_2_abdomen"]["text"]], n(32, 40, "120/80", 101, 98, 12, sugar=170), []),
    ("ta GH_TEST_014 car", "ta", [OLD["script_car"]["text"]], n(24, 15, "88/54", 128, 93, 7, rr=30, sugar=101), ["painkiller"]),
    ("ta GH_TEST_012 stroke", "ta", [OLD["script_stroke"]["text"]], n(67, 50, "186/104", 88, 96, 12, rr=18, sugar=134), ["aspirin"]),
    ("ta GH_TEST_013 bee", "ta", [OLD["script_bee"]["text"]], n(36, 25, "94/58", 132, 98, 9, rr=28, sugar=112), ["iv"]),
    ("ta GH_TEST_005 sugar", "ta", ic("GH_TEST_005"), n(43, 32, "104/86", 102, 94, 16, rr=19, sugar=46), []),
    ("ta GH_TEST_006 bike", "ta", ic("GH_TEST_006"), n(28, 20, "118/74", 124, 97, 8, rr=26), []),
    ("ta GH_TEST_010 fall", "ta", ic("GH_TEST_010"), n(52, 30, "160/95", 108, 95, 15, sugar=210), []),
    ("hi GH_TEST_002 asthma", "hi", ic("GH_TEST_002"), n(50, 40, "140/80", 105, 92, 13, rr=25, sugar=150), []),
    ("hi GH_TEST_011 fall", "hi", ic("GH_TEST_011"), n(52, 30, "160/95", 98, 95, 15, sugar=210), []),
    ("hi HI-1 fits", "hi", [NEW["HI-1"]["12"], NEW["HI-1"]["20"]], n(28, 20, "135/85", 114, 94, 10, sugar=105), ["iv"]),
    ("hi HI-2 burns", "hi", [NEW["HI-2"]["12"], NEW["HI-2"]["20"]], n(35, 25, "128/80", 108, 98, 12, sugar=130), []),
    ("hi HI-3 overdose", "hi", [NEW["HI-3"]["12"], NEW["HI-3"]["20"]], n(19, 15, "95/60", 62, 90, 8, rr=10, sugar=88), []),
    ("hi HI-4 blood vomit", "hi", [NEW["HI-4"]["12"], NEW["HI-4"]["20"]], n(61, 30, "98/64", 118, 95, 14, sugar=140), ["aspirin"]),
    ("hi HI-5 heat", "hi", [NEW["HI-5"]["12"], NEW["HI-5"]["20"]], n(44, 20, "102/68", 124, 96, 11, sugar=92), []),
    ("te TE-1 fits", "te", [NEW["TE-1"]["12"], NEW["TE-1"]["20"]], n(28, 20, "135/85", 114, 94, 10, sugar=105), ["iv"]),
    ("te TE-2 burns", "te", [NEW["TE-2"]["12"], NEW["TE-2"]["20"]], n(35, 25, "128/80", 108, 98, 12, sugar=130), []),
    ("te TE-3 overdose", "te", [NEW["TE-3"]["12"], NEW["TE-3"]["20"]], n(19, 15, "95/60", 62, 90, 8, rr=10, sugar=88), []),
    ("te TE-4 heat", "te", [NEW["TE-4"]["12"], NEW["TE-4"]["20"]], n(44, 20, "102/68", 124, 96, 11, sugar=92), []),
    ("te TE-5 blood vomit", "te", [NEW["TE-5"]["12"], NEW["TE-5"]["20"]], n(61, 30, "98/64", 118, 95, 14, sugar=140), ["aspirin"]),
    ("en GH_TEST_001 chest", "en", [CASES["en_001_chest"]["text"]], n(57, 40, "146/84", 106, 93, 9, rr=22, sugar=186), []),
    ("en asthma", "en", [CASES["en_asthma"]["text"]], n(34, 25, "128/76", 118, 89, 12, rr=30), []),
    ("en ladder", "en", [CASES["en_ladder"]["text"]], n(61, 15, "152/94", 96, 97, 7, rr=18), []),
    ("en stroke", "en", [CASES["en_stroke"]["text"]], n(68, 35, "178/96", 88, 96, 7, rr=18, sugar=112), []),
    ("en chest not given", "en", [CASES["en_chest_not_given"]["text"]], n(52, None, "150/90", 96, None, 10), ["aspirin"]),
]


def main():
    tot = {}
    for name, lang, texts, truth, ng in RUNS:
        r = read(texts, lang)["fields"]
        out = []
        t = tot.setdefault(lang, {"right": 0, "asked, right offered": 0, "asked, right missing": 0, "WRONG, not asked": 0, "not heard": 0})
        for k, want in truth.items():
            if want is None:
                continue
            f = r[F[k]]
            opts = [str(x) for x in f["options"]]
            w = str(want)
            if not opts:
                res = "not heard"
            elif opts == [w] and not f["ask"]:
                res = "right"
            elif w in opts and f["ask"]:
                res = "asked, right offered"
            elif f["ask"]:
                res = "asked, right missing"
            else:
                res = "WRONG, not asked"
            t[res] += 1
            if res != "right":
                out.append(f"{k} {w}: {res} {opts}")
        found = not_given(" ".join(texts))
        miss = [x for x in ng if not any(x in k.lower() for k in found)]
        t.setdefault("not given caught", 0)
        t.setdefault("not given MISSED", 0)
        t["not given caught"] += len(ng) - len(miss)
        t["not given MISSED"] += len(miss)
        print(f"{name:24} " + ("; ".join(out) or "all numbers right") + (f" | NOT GIVEN MISSED: {miss}" if miss else ""))
    print("\nBY LANGUAGE")
    for lang, t in tot.items():
        print(lang, t)


if __name__ == "__main__":
    main()
