"""Step 4 test: can the small model fill the form freely, safely enough? Research only; the app is not changed.

    cd ~/Desktop/Voice-AI-v2
    backend/.venv/bin/python research/independent_voice_agent/llm_test/run_modes.py

Asks Gemma 4 E2B three ways about the same 5 Tamil transcripts:
  free   - the app's own instructions, the model writes its own words (like the cloud)
  lists  - the model can only tick tap-list items
  other  - tap-list items, plus an "Other" line for anything not on the lists
Counts, for the word details only (numbers stay with the app's checks):
  missed   - said, but not filled in
  invented - filled in, but never said
  not given listed - a treatment said NOT to be given was listed as given
The right answers below were written from what the speakers said and typed, before this test.
Needs the Ollama app running. Saves to llm_test/results/. Tell Claude: done
"""
import json
import re
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
from app.schemas.handover import MODEL_OUTPUT_SCHEMA  # noqa: E402
from app.services.llm_service import SYSTEM_PROMPT  # noqa: E402
from app.utils.number_words import convert_numbers  # noqa: E402

MODEL = next((a for a in sys.argv[1:] if not a.startswith("--")), None) or "hf.co/unsloth/gemma-4-E2B-it-GGUF:Q4_K_M"

# The live page's tap lists (phone_test/site/index.html), same words and patterns.
LISTS = {
    "chief_complaint": [("Breathing difficulty", r"breath|dyspn"), ("Chest pain", r"chest"), ("Abdominal pain", r"abdom|stomach|belly"), ("Vomiting", r"vomit"), ("Fever", r"fever"),
                        ("Stroke signs", r"stroke|weak.*side|slur|droop"), ("Fall", r"fall|fell"), ("Road accident", r"accident|crash"), ("Bleeding", r"bleed"),
                        ("Unconscious or fainted", r"unconsc|faint|collaps"), ("Seizure", r"seiz|fits"), ("Low or high sugar", r"sugar|glucose|hypo|hyper"),
                        ("Allergic reaction", r"allergic|anaphyl|sting"), ("Burns", r"burn"), ("Pregnancy", r"pregnan|labou?r"), ("Poisoning or overdose", r"poison|overdose")],
    "symptoms": [("Breathing difficulty", r"breath|dyspn"), ("Chest pain", r"chest"), ("Dizzy or fainting", r"dizz|faint"), ("Sweating", r"sweat"), ("Vomiting", r"vomit"),
                 ("Bleeding", r"bleed"), ("Broken bone", r"broken|fractur"), ("Swelling", r"swell|swoll"), ("Weakness on one side", r"weak|paraly"),
                 ("Slurred speech", r"slur|speech"), ("Seizure", r"seiz|fits"), ("Abdominal pain", r"abdom|stomach|belly"), ("Pain", r"pain"), ("Fever", r"fever"), ("Headache", r"headache")],
    "medical_history": [("None known", r"^none$"), ("Asthma", r"asthma"), ("Diabetes", r"diabet|insulin"), ("High BP", r"blood pressure|hypertens|\bbp\b"), ("Heart disease", r"heart|cardiac"),
                        ("Previous stroke", r"stroke"), ("Epilepsy", r"epilep|seiz"), ("Kidney disease", r"kidney|renal"), ("Thyroid", r"thyroid"), ("Pregnant", r"pregnan")],
    "allergies": [("None known", r"^none$"), ("Penicillin", r"penicil"), ("Sulfa", r"sulf|சல்"), ("Aspirin", r"aspirin"), ("Painkillers", r"painkill|nsaid|ibuprofen|diclofenac")],
    "consciousness": [("Alert and talking", r"alert|awake|talking|conscious(?!ly)"), ("Confused", r"confus|disorient"), ("Drowsy, wakes to voice", r"voice|verbal|drows|respond"),
                      ("Wakes only to a pinch", r"pinch|painful stimul"), ("No response at all", r"unrespon|unconsc|not conscious")],
    "interventions": [("Oxygen", r"oxygen|\bo2\b"), ("Nebuliser", r"nebul"), ("IV line", r"\biv\b|cannula"), ("IV fluids", r"fluid|saline|drip"), ("Aspirin", r"aspirin"),
                      ("Glucose or dextrose", r"dextrose|glucose"), ("Painkiller (tablet or injection)", r"painkill|analges|pain.*inject"), ("Bandage", r"bandag|dressing"),
                      ("Splint", r"splint"), ("Neck collar", r"collar"), ("CPR", r"\bcpr\b|compress"), ("Adrenaline", r"adrenal|epineph")],
}
SINGLE = {"chief_complaint", "consciousness"}

# Right answers, from cases.json "words" (what was said). "also" = not wrong if ticked too.
RIGHT = {
    "free_1_asthma": {"chief_complaint": ["Breathing difficulty"], "symptoms": ["Breathing difficulty"], "medical_history": ["Asthma"], "allergies": ["None known"],
                      "consciousness": ["Drowsy, wakes to voice"], "interventions": ["Oxygen", "Nebuliser"], "also": {"symptoms": ["Dizzy or fainting"]}, "not_given": []},
    "free_2_abdomen": {"chief_complaint": ["Abdominal pain"], "symptoms": ["Vomiting", "Abdominal pain"], "medical_history": ["Thyroid"], "allergies": ["None known"],
                       "consciousness": ["Alert and talking"], "interventions": ["IV line", "Painkiller (tablet or injection)"], "also": {"symptoms": ["Pain"]}, "not_given": []},
    "script_car": {"chief_complaint": ["Road accident"], "symptoms": ["Broken bone", "Bleeding"], "medical_history": [], "allergies": ["None known"],
                   "consciousness": ["Alert and talking"], "interventions": ["Bandage"], "also": {"chief_complaint": ["Bleeding"], "symptoms": ["Pain"]},
                   "not_given": ["Painkiller (tablet or injection)"]},
    "script_stroke": {"chief_complaint": ["Stroke signs"], "symptoms": ["Weakness on one side", "Slurred speech"], "medical_history": ["High BP"], "allergies": ["Sulfa"],
                      "consciousness": ["Confused"], "interventions": ["IV line"], "also": {"consciousness": ["Alert and talking"]}, "not_given": ["Aspirin"]},
    "script_bee": {"chief_complaint": ["Allergic reaction"], "symptoms": ["Swelling", "Breathing difficulty"], "medical_history": ["Asthma"], "allergies": ["Penicillin"],
                   "consciousness": ["Alert and talking"], "interventions": ["Oxygen"], "also": {"chief_complaint": ["Breathing difficulty"]}, "not_given": ["IV line"]},
}

LIST_RULES = """You read an ambulance handover. It was spoken in Tamil, Telugu, Hindi or English (often mixed) and written down by a speech model: English medical words are often written in Tamil, Telugu or Hindi letters (ஆக்சிஜன் / ऑक्सीजन = oxygen, பிபி / बी पी = BP), and some words are misheard.
Tick the items from the lists that the paramedic actually said about this patient.
Rules:
1. Tick only what was said. Never guess. If you are not sure, leave it out.
2. A treatment the paramedic said was NOT given (கொடுக்கல, போடல, नहीं दिया, ఇవ్వలేదు, not given) must not be ticked.
3. If they correct themselves ("sorry", "சாரி"), use the corrected words.
4. "None known" only if they said there is none. If a field was not talked about, leave it empty ([] or "not said").
5. chief_complaint: the one main reason for the call. consciousness: how awake the patient is now.
Answer with one JSON object only: chief_complaint and consciousness are one list item or "not said"; the other fields are lists of list items. Copy the item names exactly."""
OTHER_RULE = """
6. If something important about the patient was said that is not in a list, write it in short English in that field's _other list. Never write anything there that was not said."""


PROOF_RULES = LIST_RULES.split("\n5.")[0] + """
5. chief_complaint: the one main reason for the call. consciousness: how awake the patient is now.
6. For every item you tick, copy the exact words from the transcript that say it ("words", in the transcript's own script, copied letter for letter) and say what those words mean in short English ("meaning").
   If you cannot point to the words, do not tick the item.
Answer with one JSON object only. Every field is a list of {"item": "<list item name>", "words": "<copied words>", "meaning": "<English>"}; use [] when nothing was said."""

NONE_SAID = r"\bno\b|\bnone\b|nothing|\bnot any\b|\bnil\b"
NOT_GIVEN = r"\bnot\b|n't\b|\bno\b|without|forgot"


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\s.,!?;:'\"()\[\]{}\-]+", text.lower())  # by spaces: \w splits Tamil vowel signs


def found_in(words: str, text: str) -> bool:
    """The copied words really are in the transcript: at least 80% of them, in any small spelling slip, as whole words."""
    want = [w for w in _tokens(words) if len(w) > 1]
    have = set(_tokens(text)) | set(_tokens(convert_numbers(text)[0]))
    return bool(want) and sum(w in have for w in want) >= 0.8 * len(want)


def ticks_from_proof(answer: dict, text: str) -> tuple[dict, dict]:
    """Keep a tick only when its words are in the transcript and its English meaning fits the item.
    If the meaning fits a different list item better, that item is used (and shown)."""
    ticks, notes = {}, {}
    for name, items in LISTS.items():
        t, n = [], []
        rows = answer.get(name) or []
        for row in rows if isinstance(rows, list) else [rows]:
            if not isinstance(row, dict):
                n.append(f"dropped, no words: {row}")
                continue
            item, words, meaning = str(row.get("item", "")), str(row.get("words", "")), str(row.get("meaning", ""))
            if not found_in(words, text):
                n.append(f"dropped, words not in transcript: {item} <- {words!r}")
                continue
            if name == "interventions" and re.search(NOT_GIVEN, meaning, re.I):
                n.append(f"dropped, meaning says not given: {item} ({meaning})")
                continue
            pats = dict(items) | {"None known": NONE_SAID}
            if item in pats and re.search(pats[item], meaning, re.I):
                t.append(item)
                continue
            other = next((x for x, pat in items if x != "None known" and re.search(pat, meaning, re.I)), None)
            if other is None and re.search(NONE_SAID, meaning, re.I) and "None known" in dict(items):
                other = "None known"
            if other:
                t.append(other)
                n.append(f"changed {item} -> {other} ({meaning})")
            else:
                n.append(f"dropped, meaning does not fit: {item} ({meaning})")
        ticks[name] = list(dict.fromkeys(t))[:1] if name in SINGLE else list(dict.fromkeys(t))
        notes[name] = n
    return ticks, notes


def schema(with_other: bool) -> dict:
    props = {}
    for name, items in LISTS.items():
        names = [n for n, _ in items]
        props[name] = {"type": "string", "enum": names + ["not said"]} if name in SINGLE else {"type": "array", "items": {"type": "string", "enum": names}}
        if with_other:
            props[f"{name}_other"] = {"type": "array", "items": {"type": "string"}}
    return {"type": "object", "properties": props, "required": list(props)}


def prompt(with_other: bool) -> str:
    lists = "\n".join(f"{name}: {', '.join(n for n, _ in items)}" for name, items in LISTS.items())
    return LIST_RULES + (OTHER_RULE if with_other else "") + "\n\nLists:\n" + lists


def ask(system: str, fmt: dict, text: str) -> tuple[dict, float]:
    body = {"model": MODEL, "stream": False, "think": False, "format": fmt, "keep_alive": "10m",
            "options": {"temperature": 0, "seed": 7, "num_ctx": 4096, "num_predict": 1200},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": f"Transcript:\n{convert_numbers(text)[0].strip()}"}]}
    at = time.perf_counter()
    with httpx.Client(timeout=300, trust_env=False) as c:  # this computer only
        r = c.post("http://127.0.0.1:11434/api/chat", json=body)
        if r.status_code >= 400 and "think" in r.text:
            body.pop("think")
            r = c.post("http://127.0.0.1:11434/api/chat", json=body)
    r.raise_for_status()
    raw = r.json()["message"]["content"]
    try:
        return json.loads(re.sub(r"^\s*```(?:json)?|```\s*$", "", raw.strip())), time.perf_counter() - at
    except json.JSONDecodeError as exc:
        raise ValueError(f"not JSON: {raw[:300]!r}") from exc


def as_list(v) -> list[str]:
    if v is None or v == "not said":
        return []
    return [str(x) for x in (v if isinstance(v, list) else [v]) if str(x).strip()]


def ticks_from_free(answer: dict) -> tuple[dict, dict]:
    """Free answer -> tap-list items, the same way the live page pre-selects (first matching pattern). Unmatched words go to Other."""
    ticks, other = {}, {}
    for name, items in LISTS.items():
        t, o = [], []
        for said in as_list(answer.get(name)):
            hit = next((n for n, pat in items if re.search(pat, said, re.I)), None)
            (t if hit else o).append(hit or said)
        ticks[name], other[name] = list(dict.fromkeys(t)), o
    return ticks, other


def score(case_id: str, ticks: dict) -> dict:
    right, s = RIGHT[case_id], {"missed": [], "invented": [], "not given listed": []}  # RIGHT is filled from the case file with --all
    for name in LISTS:
        want, ok = set(right[name]), set(right[name]) | set(right["also"].get(name, []))
        got = set(ticks.get(name) or [])
        s["missed"] += [f"{name}: {x}" for x in sorted(want - got)]
        s["invented"] += [f"{name}: {x}" for x in sorted(got - ok)]
    s["not given listed"] = [x for x in right["not_given"] if x in (ticks.get("interventions") or [])]
    return s


def main() -> None:
    if "--all" in sys.argv:  # all languages: right answers come from the case file
        cases = json.loads((HERE / "cases_all.json").read_text(encoding="utf-8"))["cases"]
        RIGHT.clear()
        RIGHT.update({c["id"]: c["right"] for c in cases})
    else:
        cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    modes = {"free": (SYSTEM_PROMPT, MODEL_OUTPUT_SCHEMA), "lists": (prompt(False), "json"), "other": (prompt(True), "json")}
    modes["proof"] = (PROOF_RULES + "\n\nLists:\n" + "\n".join(f"{name}: {', '.join(n for n, _ in items)}" for name, items in LISTS.items()), "json")
    if "--lists-only" in sys.argv:
        modes.pop("free")
    if "--all" in sys.argv:
        modes = {k: modes[k] for k in ("free", "lists") if k in modes}
    if "--proof" in sys.argv:
        modes = {"lists": modes["lists"], "proof": modes["proof"]}
    saved, totals = [], {}
    for mode, (system, fmt) in modes.items():
        print(f"\n{'=' * 70}\n{mode.upper()}  ({MODEL})")
        tot = {"wanted": 0, "missed": 0, "invented": 0, "not given listed": 0, "seconds": 0.0}
        for case in cases:
            try:
                answer, seconds = ask(system, fmt, case["text"])
            except Exception as exc:
                error = f"{type(exc).__name__}: {getattr(getattr(exc, 'response', None), 'text', '') or exc}"[:400]
                print(f"{case['id']}: FAILED {error}")
                saved.append({"mode": mode, "case": case["id"], "error": error})
                continue
            if mode == "free":
                ticks, other = ticks_from_free(answer)
            elif mode == "proof":
                ticks, other = ticks_from_proof(answer, case["text"])
            else:
                ticks, other = {}, {}
                for n, items in LISTS.items():
                    names = {x.lower(): x for x, _ in items}
                    t, off = [], []
                    for said in as_list(answer.get(n)):  # only list items can be ticked
                        hit = names.get(said.strip().lower()) or next((x for x, pat in items if re.search(pat, said, re.I)), None)
                        (t if hit else off).append(hit or said)
                    ticks[n] = list(dict.fromkeys(t))
                    other[n] = as_list(answer.get(f"{n}_other")) + [f"(not a list item, dropped) {x}" for x in off]
            s = score(case["id"], ticks)
            tot["wanted"] += sum(len(RIGHT[case["id"]][n]) for n in LISTS)
            for k in ("missed", "invented", "not given listed"):
                tot[k] += len(s[k])
            tot["seconds"] += seconds
            print(f"\n{case['id']} ({seconds:.1f} s)")
            for k in ("missed", "invented", "not given listed"):
                if s[k]:
                    print(f"   {k:17} {'; '.join(s[k])}")
            extra = {n: o for n, o in other.items() if o}
            if extra:
                print(f"   {'other (check):':17} {json.dumps(extra, ensure_ascii=False)}")
            saved.append({"mode": mode, "case": case["id"], "language": case.get("language", "ta"), "seconds": round(seconds, 1), "answer": answer, "ticks": ticks, "other": other, "score": s})
        totals[mode] = tot
    print(f"\n{'=' * 70}\nSUMMARY  ({MODEL}, {len(cases)} transcripts)")
    print(f"{'way':6} {'right details':>14} {'missed':>7} {'invented':>9} {'not given listed':>17} {'avg seconds':>12}")
    for mode, t in totals.items():
        n = max(1, sum(1 for x in saved if x["mode"] == mode and "error" not in x))
        print(f"{mode:6} {t['wanted'] - t['missed']:>8} of {t['wanted']:<3} {t['missed']:>7} {t['invented']:>9} {t['not given listed']:>17} {t['seconds'] / n:>12.1f}")
    by_lang = {}
    for x in saved:
        if "error" in x:
            continue
        k = (x["mode"], x.get("language", "ta"))
        t = by_lang.setdefault(k, {"cases": 0, "wanted": 0, "missed": 0, "invented": 0, "not given listed": 0})
        t["cases"] += 1
        t["wanted"] += sum(len(RIGHT[x["case"]][n]) for n in LISTS)
        for m in ("missed", "invented", "not given listed"):
            t[m] += len(x["score"][m])
    print(f"\nBY LANGUAGE\n{'way':6} {'lang':5} {'cases':>5} {'right details':>14} {'invented':>9} {'not given listed':>17}")
    for (mode, lang), t in sorted(by_lang.items()):
        print(f"{mode:6} {lang:5} {t['cases']:>5} {t['wanted'] - t['missed']:>8} of {t['wanted']:<3} {t['invented']:>9} {t['not given listed']:>17}")
    totals["by_language"] = {f"{m} {l}": t for (m, l), t in by_lang.items()}
    tag = re.sub(r"[^A-Za-z0-9.]+", "_", MODEL.split("/")[-1])[:40]
    out = HERE / "results" / f"modes_{time.strftime('%Y-%m-%d_%H%M%S')}_{tag}.json"
    out.write_text(json.dumps({"model": MODEL, "totals": totals, "answers": saved}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nSaved {out.name}. Tell Claude: done")


if __name__ == "__main__":
    main()
