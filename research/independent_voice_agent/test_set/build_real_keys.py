"""The real-voice part of the fixed test set: every recording we have, with the right answers.
Numbers and lists come from the scripts / patient cards (checks_audit/audit.py, llm_test/cases_all.json) and from Guru's taps on the
phone, with the taps that were themselves wrong corrected from what was said (noted below). Writes test_set/real_keys.json."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "checks_audit"))
import audit  # noqa: E402

F = audit.F
CASE_OF = {"free_1_asthma": "free_1_asthma", "free_2_abdomen": "free_2_abdomen", "GH_TEST_014": "script_car", "GH_TEST_012": "script_stroke",
           "GH_TEST_013": "script_bee", "GH_TEST_005": "ta_005_low_sugar", "GH_TEST_006": "ta_006_bike", "GH_TEST_010": "ta_010_fall",
           "GH_TEST_002": "hi_002_asthma", "GH_TEST_011": "hi_011_fall", "GH_TEST_001": "en_001_chest", "asthma": "en_asthma", "ladder": "en_ladder",
           "stroke": "en_stroke", "chest": "en_chest_not_given", **{f"HI-{i}": f"hi_new_{i}" for i in range(1, 6)}, **{f"TE-{i}": f"te_new_{i}" for i in range(1, 6)}}
LISTS = ("chief_complaint", "symptoms", "medical_history", "allergies", "vitals.consciousness", "interventions")
out = []
for name, lang, texts, truth, _ in audit.RUNS:
    key = next((c for k, c in CASE_OF.items() if k in name.split()[1:] or name.split()[1] == k or (k in name and lang == "en")), None)
    right = audit.CASES[key]["right"] if key in audit.CASES else {}
    lists = {f: right.get("consciousness" if f == "vitals.consciousness" else f) for f in LISTS if right}
    also = {("vitals.consciousness" if f == "consciousness" else f): v for f, v in right.get("also", {}).items()} if right else {}
    out.append({"id": name, "language": lang, "source": "script or patient card", "texts": texts,
                "numbers": {F[k]: v for k, v in truth.items() if v is not None}, "lists": lists if right else {}, "also": also})

# Phone tries: Guru's taps, corrected where the tap was wrong (what was said is in the recording's own text)
FIX = {
    "2026-12-22_005858_74f6": {"vitals.blood_glucose": 219, "vitals.consciousness": ["Confused"]},  # said "டூ நின்டீன்", "கன்ஃப்யூஷனாக"
    "2026-12-22_011704_679f": {"vitals.blood_glucose": None, "vitals.pulse": None, "medical_history": ["High BP"], "interventions": ["Oxygen", "Aspirin"]},
    "2026-12-22_013225_c2da": {"symptoms": ["Dizzy or fainting", "Abdominal pain"]},  # "தலை சுத்திது", not headache
    "2026-12-21_134539_6648": {"medical_history": ["Diabetes", "High BP"], "vitals.consciousness": None},  # "बीपी और शुगर की दवा"
    "2026-12-22_125941_a210": {"allergies": None},  # the two listens disagree on "अलर्जी (नहीं) है"
    "2026-12-21_235721_8fbb": {"symptoms": ["Dizzy or fainting"]},  # "కళ్లు తిరిగి పడిపోయింది"
    "2026-12-22_133055_842c": {"allergies": ["Penicillin"]},  # "पेसिलिन से अलर्जी है"; the tap came from an unclear answer
    # Phone try with the read-back, 22 December evening. Taps that kept a wrong green value are corrected from what was said:
    "2026-12-22_210441_427f": {"vitals.consciousness": ["Confused"]},  # "conscious, looks confused": confused, not alert
    "2026-12-22_212340_3649": {"chief_complaint": ["Seizure"], "vitals.consciousness": ["Drowsy, wakes to voice"]},  # "வலிப்பு வந்திருக்கு", "குரல் கொடுத்தா கண்ணு துறக்குறாரு"
    "2026-12-22_213034_1c45": {"chief_complaint": None, "symptoms": ["Swelling", "Pain"]},  # a snake bite: on no list; "सूजन और तेज़ दर्द"
    "2026-12-22_231030_5d8f": {"chief_complaint": ["Unconscious or fainted"], "symptoms": []},  # collapsed in the heat (same story as TE-4); no symptom from the list
    # Scripted tries, 23 December (test_set/phone_scripts_2026-12-23.md). The pulse was changed to 120 on purpose at the read-back.
    "2026-12-23_211159_4ecf": {"vitals.pulse": 110, "interventions": ["Oxygen"]},  # "இவ லைன் இன்னும் போடணும்": still to be put; aspirin not heard
    "2026-12-23_211829_574d": {"vitals.pulse": 96},
    "2026-12-23_212423_ee98": {"vitals.pulse": 104, "medical_history": ["None known"]},  # "ఏ పాత జబ్బు లేదు"
    "2026-12-23_213011_884a": {"vitals.pulse": 88, "symptoms": ["Weakness on one side", "Slurred speech"], "medical_history": ["Diabetes", "High BP"],
                               "allergies": ["Sulfa"], "interventions": ["IV line"]},  # "aspirin not given"
    # The same scripts again, 23 December night, after the fixes
    "2026-12-23_225823_bb02": {"vitals.pulse": 110, "symptom_onset": None},  # both listens heard 48 (script: 40): not known which was said
    "2026-12-23_231050_7522": {"vitals.pulse": 96, "symptoms": None},  # the listens lost part of the injuries sentence
    "2026-12-23_231854_9163": {"vitals.pulse": 104},
    "2026-12-23_232838_db21": {"vitals.pulse": 88, "interventions": ["IV line"]},
}
RENAME = {"Conscious": "Alert and talking", "Alert and difficultly in talking": "Alert and talking", "Saline started": "IV fluids", "injury: head": None,
          "Pain in right leg": None}
NUMS = ("patient.age", "symptom_onset", "eta_minutes", "vitals.blood_pressure", "vitals.pulse", "vitals.respiratory_rate", "vitals.spo2", "vitals.blood_glucose")
for f in sorted((HERE.parent / "test_results" / "phone").glob("2026-12-2*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    dec, texts = d.get("decided") or {}, [d[k] for k in ("first", "second") if d.get(k)]
    if not dec or not texts or "132933" in f.name:  # 132933: a mistake, Guru said to ignore it
        continue
    fix = FIX.get(f.stem, {})
    numbers = {k: (fix[k] if k in fix else (dec[k][0] if dec.get(k) else None)) for k in NUMS}
    lists = {}
    for k in LISTS:
        v = fix[k] if k in fix else dec.get(k)
        if v is None:
            continue
        lists[k] = [RENAME.get(x, x) for x in v if RENAME.get(x, x)]
    out.append({"id": f.stem, "language": d["language"], "source": "phone try, Guru's taps (corrected)", "audio": f"test_results/phone/{f.stem}.wav",
                "texts": texts, "numbers": {k: v for k, v in numbers.items() if v is not None}, "lists": lists, "also": {}})
# Guru's own English recordings (22 December), Parakeet TDT on the Mac; the same three stories as his Hindi phone tries (confirmed by Guru)
en = json.loads((HERE.parent / "test_results" / "parakeet" / "english_own_2026-12-22.json").read_text(encoding="utf-8"))
ENG = {
    "ENG-1": ({"patient.age": 51, "symptom_onset": 20, "vitals.blood_pressure": "166/102", "vitals.pulse": 112, "vitals.spo2": 91, "vitals.blood_glucose": 256, "eta_minutes": 12},
              {"chief_complaint": ["Chest pain"], "symptoms": ["Chest pain", "Sweating"], "medical_history": ["Diabetes", "High BP"], "allergies": ["None known"],
               "interventions": ["Aspirin", "Oxygen"]}, {}),
    "ENG-2": ({"patient.age": 26, "symptom_onset": 15, "vitals.blood_pressure": "108/72", "vitals.pulse": 124, "vitals.spo2": 90, "vitals.blood_glucose": 118, "eta_minutes": 8},
              {"chief_complaint": ["Road accident"], "symptoms": ["Broken bone"], "medical_history": ["None known"], "allergies": ["None known"],
               "vitals.consciousness": ["Drowsy, wakes to voice"], "interventions": ["Neck collar", "Splint", "Bandage"]}, {"symptoms": ["Dizzy or fainting"]}),
    "ENG-3": ({"patient.age": 69, "symptom_onset": 30, "vitals.blood_pressure": "140/88", "vitals.pulse": 136, "vitals.spo2": 86, "vitals.blood_glucose": 183, "eta_minutes": 15},
              {"chief_complaint": ["Breathing difficulty"], "symptoms": ["Breathing difficulty", "Cough"], "medical_history": ["Asthma"], "allergies": ["Penicillin"],
               "interventions": ["Nebuliser", "IV line"]}, {}),
}
for k, (numbers, lists, also) in ENG.items():
    out.append({"id": k, "language": "en", "source": "Guru's own English recording", "audio": f"recordings/{k}.m4a", "texts": [en[k]["ctc"], en[k]["tdt"]],
                "numbers": numbers, "lists": lists, "also": also})
(HERE / "real_keys.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(out), "recordings;", {l: sum(1 for o in out if o["language"] == l) for l in ("ta", "hi", "te", "en")})
