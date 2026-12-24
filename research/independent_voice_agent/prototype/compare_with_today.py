"""Run today's complete fallback on one new recording, then give Llama the new speech model's words instead.

    backend/.venv/bin/python research/independent_voice_agent/prototype/compare_with_today.py GH_TEST_012 ta

Changes nothing in the app: temporary database and media folder; the result goes to test_results/indicconformer/.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
BACKEND = HERE.parents[1] / "backend"
name, language = sys.argv[1], sys.argv[2]
SHOW = ("patient.age", "patient.sex", "symptom_onset", "vitals.blood_pressure", "vitals.pulse", "vitals.respiratory_rate", "vitals.spo2",
        "vitals.blood_glucose", "vitals.consciousness", "chief_complaint", "symptoms", "medical_history", "allergies", "interventions", "eta_minutes")


def main() -> None:
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    want = json.loads((HERE / "expected_outputs" / f"{name}_{language}.json").read_text(encoding="utf-8"))
    out = HERE / "test_results" / "indicconformer" / f"{name}_with_today.json"
    new_text = json.loads((HERE / "test_results" / "indicconformer" / f"{name}.json").read_text(encoding="utf-8"))["indicconformer_12s"]["text"]
    path = next((HERE / "recordings").glob(f"{name}.*"))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/check.db"
        os.environ["MEDIA_DIR"] = f"{tmp}/media"
        from app.db import get_engine, init_db
        from app.services.handover_service import process_recording
        from app.services.llm_service import get_llm_service
        from app.utils.text_metrics import number_accuracy

        init_db()
        print("Running today's fallback. This can take 2 to 3 minutes...", flush=True)
        d = process_recording(path.read_bytes(), path.name)
        score = number_accuracy(want["spoken_numbers"], d.transcript.text)
        today = {n: f.model_dump(mode="json") for n, f in d.fields.items()}
        result = {"today": {"transcript": d.transcript.model_dump(mode="json"), "numbers": score, "fields": today,
                            "timings": d.timings.model_dump(mode="json"), "llm_error": d.extraction_error}}
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print("Now Llama with the new model's words...", flush=True)
        try:
            r = get_llm_service().extract(new_text)
            new = {n: f.model_dump(mode="json") for n, f in r.fields.items()}
            result["new_words_with_llama"] = {"fields": new, "llm_ms": r.llm_ms}
        except Exception as exc:
            new = {}
            result["new_words_with_llama"] = {"error": f"{type(exc).__name__}: {exc}"}
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        get_engine().dispose()
    say = lambda f: "-" if not f else f"{f['value']} [{f['status']}]" + (f" options {f['alternatives']}" if f["alternatives"] else "")
    print(f"\nToday heard: {d.transcript.text}\nNumbers {score['correct']}/{score['total']}, speech {d.timings.asr_ms / 1000:.1f} s, total {d.timings.total_ms / 1000:.1f} s")
    for n in SHOW:
        print(f"{n}\n   today: {say(today.get(n))}\n   new:   {say(new.get(n))}")
    print("\nDONE. Tell Claude: done")


if __name__ == "__main__":
    main()
