"""Compare speech models on the same Hindi and Tamil recordings, on this Mac.

    python scripts/compare_asr.py              # downloads about 1.5 GB more the first time
    python scripts/compare_asr.py --only ta

Scored on the numbers only. Tamil: the blood pressure and SpO2 were checked by ear by the speaker, and differ
from the script. Hindi: still the numbers in the script, a provisional answer key. Results are saved in tests/audio_tests/results/compare.
"""

import argparse
import gc
import json
import os
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
AUDIO_TESTS = BACKEND / "tests" / "audio_tests"
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
sys.stdout.reconfigure(line_buffering=True)

SCRIPT_NUMBERS = {"hi": ("GH_TEST_002", "50 40 140 80 105 25 150 92 13"), "ta": ("GH_TEST_005", "43 32 104 86 102 19 94 46 16")}
# (model, recording, language told to Whisper, processor)
RUNS = (
    ("itsskofficial/livewhisper-ta-medium", "ta", "ta", "cpu"),  # vasista22/whisper-tamil-medium
    ("itsskofficial/livewhisper-ta-medium", "ta", "ta", "mps"),
    ("large-v3-turbo", "hi", "hi", "cpu"),
    ("large-v3-turbo", "hi", "hi", "mps"),
    ("Hub84/faster-whisper-hinglish-prime", "hi", "en", "mps"),  # Oriserve Hinglish model: writes English letters
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", choices=("hi", "ta"))
    args = parser.parse_args()
    from app.services.asr_service import ASRService
    from app.utils.text_metrics import number_accuracy

    out = AUDIO_TESTS / "results" / "compare"
    out.mkdir(parents=True, exist_ok=True)
    table = []
    for model, recording, language, device in RUNS:
        if args.only not in (None, recording):
            continue
        name, numbers = SCRIPT_NUMBERS[recording]
        path = next((AUDIO_TESTS / "recordings").glob(f"{name}.*"), None)
        if not path:
            print(f"{name}: recording not found")
            continue
        where = "GPU (experimental)" if device == "mps" else "CPU"
        print(f"\n{'=' * 70}\n{model} on {where}: loading (a new model is downloaded first, which can take several minutes)")
        service = ASRService(model_name=model, beam_size=5, device=device)
        try:
            service.load()
            r = service.transcribe(path, language=language)
            score = number_accuracy(numbers, r.text)
            print(f"{name}, {r.asr_ms / 1000:.1f} s for {r.audio_duration_sec:.0f} s\n{r.text}")
            print(f"Numbers {score['correct']}/{score['total']}, missing {score['missing']}, extra {score['extra']}")
            for w in r.warnings:
                print(f"WARNING: {w}")
            table.append((model, recording, where, f"{score['correct']}/{score['total']}", f"{r.asr_ms / 1000:.1f} s"))
            tag = re.sub(r"[^\w.-]", "_", model)
            (out / f"{name}__{tag}__{device}.json").write_text(json.dumps({**r.model_dump(), "numbers": score}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:  # one model failing must not stop the others
            print(f"ERROR: {type(exc).__name__}: {exc}")
            table.append((model, recording, where, "failed", ""))
        service.unload()
        del service
        gc.collect()
    print(f"\n{'=' * 70}\n{'Model':40} {'Voice':6} {'Runs on':20} {'Numbers':9} Time")
    for row in table:
        print(f"{row[0]:40} {row[1]:6} {row[2]:20} {row[3]:9} {row[4]}")
    (out / "summary.txt").write_text("\n".join(" | ".join(r) for r in table), encoding="utf-8")
    print("\nFinished. Reply 'done' in the chat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
