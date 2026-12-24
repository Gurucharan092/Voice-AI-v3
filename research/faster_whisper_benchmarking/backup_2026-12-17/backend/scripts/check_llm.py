"""Run the 12 test transcripts through the real local model and score every field.

    cd backend
    python scripts/check_llm.py                       # LOCAL_LLM_MODEL (llama3.2:3b)
    python scripts/check_llm.py --model qwen2.5:3b --only LLM-05

"Model" = what the model wrote by itself. "Final" = after the fact check against the transcript.
Results are saved in tests/audio_tests/results/llm.
"""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
TESTS = BACKEND / "tests"
sys.path.insert(0, str(BACKEND))
sys.stdout.reconfigure(line_buffering=True)


def same(a, b) -> bool:
    norm = lambda v: [str(x).lower() for x in v] if isinstance(v, list) else v.lower().replace(" ", "") if isinstance(v, str) else v
    return norm(a) == norm(b)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model")
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--replay", action="store_true", help="re-check the saved Llama answers; needs no model")
    args = parser.parse_args()
    from app.services.llm_service import LLMService

    service = LLMService(model=args.model)
    saved = {}
    if args.replay:
        recording = json.loads((TESTS / "llm_real_answers.json").read_text(encoding="utf-8"))
        saved, service.model = recording["answers"], recording["model"] + " (saved answers)"
    state = {"available": True} if args.replay else service.status()
    if not state["available"]:
        print(f"ERROR: {state['detail']}")
        return 1
    cases = json.loads((TESTS / "llm_cases.json").read_text(encoding="utf-8"))
    cases = [c for c in cases if not args.only or c["id"] in args.only]
    rows, totals = [], {"fields": 0, "model_right": 0, "final_right": 0, "model_invented": 0, "final_invented": 0,
                        "final_wrong": 0, "checks": 0, "checks_right": 0, "failed": 0}
    print(f"Model {service.model}, {len(cases)} transcripts")
    for c in cases:
        text = c.get("transcript") or (TESTS / c["transcript_file"]).read_text(encoding="utf-8")
        if args.replay:
            service._chat = lambda _messages, raw=saved[c["id"]]: {"message": {"content": raw}}
        try:
            r = service.extract(text)
        except Exception as exc:
            totals["failed"] += 1
            rows.append({"id": c["id"], "error": f"{type(exc).__name__}: {exc}"})
            print(f"{c['id']}  ERROR {type(exc).__name__}: {exc}")
            continue
        raw = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", r.raw_output.strip()))
        problems = []
        for name, want in c["expected"].items():
            if name == "onset_minutes":
                final, model = r.data.symptom_onset.minutes_ago, None
            else:
                final, model = r.fields[name].value, raw.get(name.split(".")[-1])
            totals["fields"] += 1
            final_ok = same(final, want) or (want is None and not final)
            model_ok = final_ok if name == "onset_minutes" else same(model, want) or (want is None and model in (None, "", []))
            totals["final_right"] += final_ok
            totals["model_right"] += model_ok
            if want is None:
                totals["model_invented"] += not model_ok
                totals["final_invented"] += not final_ok
            if not final_ok:
                # An empty value that is flagged is safe; a different value shown as a fact is not
                unsafe = bool(final) and (name not in r.fields or r.fields[name].status.value == "extracted")
                totals["final_wrong"] += unsafe
                problems.append(f"{name}: want {want}, got {final}" + (" (WRONG, not flagged)" if unsafe else " (left for review)"))
        for kind, status in (("conflicting", "conflicting"), ("uncertain", "uncertain")):
            for name in c.get(kind, []):
                ok = r.fields[name].status.value == status
                totals["checks"] += 1; totals["checks_right"] += ok
                if not ok: problems.append(f"{name}: not marked {status}")
        for name in c.get("corrected", []):
            ok = bool(r.fields[name].corrected_from)
            totals["checks"] += 1; totals["checks_right"] += ok
            if not ok: problems.append(f"{name}: correction not recorded")
        for name in c.get("missing", []):
            ok = name in r.data.missing_fields
            totals["checks"] += 1; totals["checks_right"] += ok
            if not ok: problems.append(f"{name}: not listed as missing")
        for name, word in c.get("contains", {}).items():
            ok = word in json.dumps(r.fields[name].value or "", ensure_ascii=False).lower()
            totals["checks"] += 1; totals["checks_right"] += ok
            if not ok: problems.append(f"{name}: '{word}' not found")
        for name, word in c.get("forbidden", {}).items():
            ok = word not in json.dumps(r.fields[name].value or "", ensure_ascii=False).lower()
            totals["checks"] += 1; totals["checks_right"] += ok
            if not ok: problems.append(f"{name}: '{word}' should not be there")
        print(f"{c['id']}  {r.llm_ms / 1000:5.1f} s  {'all correct' if not problems else '; '.join(problems)}")
        rows.append({"id": c["id"], "about": c["about"], "problems": problems, **r.model_dump(mode="json")})
    times = sorted(r["llm_ms"] for r in rows if "llm_ms" in r)
    summary = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "model": service.model, "cases": len(cases),
               **totals, "median_ms": times[len(times) // 2] if times else None}
    t = totals
    print(f"\nValid answers:          {len(cases) - t['failed']}/{len(cases)}")
    print(f"Fields right, model:    {t['model_right']}/{t['fields']}")
    print(f"Fields right, final:    {t['final_right']}/{t['fields']}")
    print(f"Invented values:        model {t['model_invented']}, final {t['final_invented']}")
    print(f"Wrong and not flagged:  {t['final_wrong']}")
    print(f"Corrections, conflicts, missing, text: {t['checks_right']}/{t['checks']}")
    print(f"Median time:            {(summary['median_ms'] or 0) / 1000:.1f} s")
    out = TESTS / "audio_tests" / "results" / "llm"
    out.mkdir(parents=True, exist_ok=True)
    if args.replay:
        return 0
    name = re.sub(r"[^\w.-]", "_", service.model)
    (out / f"{name}.json").write_text(json.dumps({"summary": summary, "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if t["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
