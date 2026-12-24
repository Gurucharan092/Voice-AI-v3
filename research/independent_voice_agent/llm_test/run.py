"""Does a small local LLM understand the phone's Tamil transcripts? Research only; the app is not changed.

    backend/.venv/bin/python research/independent_voice_agent/llm_test/run.py gemma4:e2b qwen3:1.7b llama3.2:3b

Uses the app's own instructions to the model and its own checks (read, not changed). Each answer is saved in llm_test/results/.
Needs Ollama running and the models pulled. The model reads the Tamil text directly: there is no English second listen on the phone.
"""
import json
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
from app.schemas.handover import MODEL_OUTPUT_SCHEMA  # noqa: E402
from app.services.llm_service import SYSTEM_PROMPT  # noqa: E402
from app.utils.fact_check import check_extraction  # noqa: E402
from app.utils.number_words import convert_numbers  # noqa: E402

NUMBERS = {"age": "patient.age", "sex": "patient.sex", "blood_pressure": "vitals.blood_pressure", "pulse": "vitals.pulse", "respiratory_rate": "vitals.respiratory_rate",
           "spo2": "vitals.spo2", "blood_glucose": "vitals.blood_glucose", "eta_minutes": "eta_minutes"}
WORDS = ("chief_complaint", "symptoms", "medical_history", "allergies", "consciousness", "interventions")


def ask(model: str, text: str) -> tuple[dict, float]:
    body = {"model": model, "stream": False, "think": False, "format": MODEL_OUTPUT_SCHEMA, "keep_alive": "10m",
            "options": {"temperature": 0, "seed": 7, "num_ctx": 4096, "num_predict": 700},
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": f"Transcript:\n{convert_numbers(text)[0].strip()}"}]}
    at = time.perf_counter()
    with httpx.Client(timeout=300, trust_env=False) as c:  # this computer only
        r = c.post("http://127.0.0.1:11434/api/chat", json=body)
        if r.status_code >= 400 and "think" in r.text:
            body.pop("think")
            r = c.post("http://127.0.0.1:11434/api/chat", json=body)
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"]), time.perf_counter() - at


def main() -> None:
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    for model in sys.argv[1:]:
        print(f"\n{'=' * 70}\n{model}")
        total = {"model right": 0, "final right": 0, "final wrong, not flagged": 0, "numbers": 0}
        saved = []
        for case in cases:
            try:
                answer, seconds = ask(model, case["text"])
            except Exception as exc:
                print(f"{case['id']}: FAILED {type(exc).__name__}: {str(exc)[:200]}")
                continue
            _, fields = check_extraction(answer, case["text"])
            print(f"\n{case['id']} ({seconds:.1f} s)")
            for key, want in case["numbers"].items():
                if key == "onset_minutes" or want is None:
                    continue
                f = fields[NUMBERS[key]]
                said = answer.get(key)
                total["numbers"] += 1
                total["model right"] += str(said) == str(want)
                total["final right"] += str(f.value) == str(want)
                bad = f.value is not None and str(f.value) != str(want) and f.status.value == "extracted"
                total["final wrong, not flagged"] += bad
                if str(f.value) != str(want) or str(said) != str(want):
                    print(f"   {key:16} spoken {want!s:8} model {said!s:8} after checks {f.value!s:8} {f.status.value}{'  <-- WRONG, NOT FLAGGED' if bad else ''}")
            for key in WORDS:
                print(f"   {key:16} wanted: {case['words'][key] or '-'}\n   {'':16} model:  {answer.get(key)}")
            print(f"   {'not given':16} wanted: {case['words']['not_given'] or '-'}")
            saved.append({"case": case["id"], "seconds": round(seconds, 1), "answer": answer})
        print(f"\n{model}: numbers {total['numbers']}, model right {total['model right']}, after checks {total['final right']}, wrong and not flagged {total['final wrong, not flagged']}")
        (out / f"{model.replace(':', '_').replace('/', '_')}.json").write_text(json.dumps({"totals": total, "answers": saved}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nSaved in {out}. Tell Claude: done")


if __name__ == "__main__":
    main()
