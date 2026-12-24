"""Scores the phone's checks on the fixed test set: for every detail with a known right answer, is it filled right without a tap,
asked (a question to the paramedic), filled WRONG without a question (must be 0), or missed.
    python research/independent_voice_agent/test_set/score.py [real_keys.json] [--detail]
"""
import json
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "backend"), str(HERE.parent / "phone_test" / "rules"), str(HERE.parent / "prototype")]
from phone_rules import read  # noqa: E402

LISTS = ("chief_complaint", "symptoms", "medical_history", "allergies", "vitals.consciousness", "interventions")


def score(keys_file, detail=False):
    keys = json.loads(Path(keys_file).read_text(encoding="utf-8"))
    reads = [{"id": k["id"], "texts": k["texts"], **read(k["texts"], k["language"])} for k in keys]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "in.json").write_text(json.dumps(reads, ensure_ascii=False), encoding="utf-8")
        subprocess.run(["/usr/local/bin/node", str(HERE / "phone_logic.mjs"), f"{tmp}/in.json", f"{tmp}/out.json"], check=True)
        lists = json.loads((Path(tmp) / "out.json").read_text(encoding="utf-8"))
    total, wrong = defaultdict(Counter), []
    for k, r in zip(keys, reads):
        lang = k["language"]
        for name, want in k["numbers"].items():
            f = r["fields"][name]
            opts, w = [str(x) for x in f["options"]], str(want)
            if len(opts) == 1 and not f["ask"]:
                res = "filled right" if opts == [w] else "WRONG"
            elif f["ask"]:
                res = "asked" if w in opts else "asked (type it)"
            else:
                res = "missed"
            total[lang][res] += 1
            total[lang + " numbers"][res] += 1
            if res == "WRONG" or detail and res != "filled right":
                wrong.append(f"{k['id']}: {name} {w} -> {res} {opts} {f.get('note', '')}")
        for name, want in k["lists"].items():
            if want is None:
                continue
            got, ok = lists[k["id"]][name], set(want) | set(k.get("also", {}).get(name, []))
            if "IV fluids" in want:
                ok.add("IV line")  # fluids run through an IV line: naming the line too is not wrong
            if not want:  # nothing was said: asking about it, or leaving it empty, are both right; filling something is not
                res = "WRONG" if got["filled"] and set(got["filled"]) - ok else "nothing said"
            elif got["filled"] is not None:
                filled = set(got["filled"])
                res = "WRONG" if filled - ok else "filled right" if set(want) <= filled else "filled, part missing"
            elif got["ask"]:
                res = "asked"
            else:
                res = "missed"
            total[lang][res] += 1
            total[lang + " lists"][res] += 1
            if res == "WRONG" or detail and res != "filled right":
                wrong.append(f"{k['id']}: {name} {want} -> {res} {got}")
    return total, wrong


def report(total):
    rows = []
    for lang in ("ta", "hi", "te", "en"):
        for part in ("", " numbers", " lists"):
            t = total.get(lang + part)
            if not t:
                continue
            n = sum(t.values()) - t["nothing said"]  # the share is of details that were said
            rows.append(f"{(lang + part):12} {n:4} details | filled right {100 * t['filled right'] / n:5.1f}% | asked {100 * (t['asked'] + t['asked (type it)']) / n:5.1f}%"
                        f" | part missing {t['filled, part missing']:3} | missed {t['missed']:3} | WRONG without a question {t['WRONG']:3}")
    all_ = sum((total[l] for l in ("ta", "hi", "te", "en") if l in total), Counter())
    n = sum(all_.values()) - all_["nothing said"]
    rows.append(f"{'ALL':12} {n:4} details | filled right {100 * all_['filled right'] / n:5.1f}% | WRONG without a question {all_['WRONG']}")
    return "\n".join(rows)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    total, wrong = score(args[0] if args else HERE / "real_keys.json", detail="--detail" in sys.argv)
    print(report(total))
    if wrong:
        print("\n" + "\n".join(wrong))
