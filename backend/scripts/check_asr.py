"""Transcribe recordings with the local Faster-Whisper service and print what it heard.

    cd backend
    python scripts/check_asr.py                                # every file in tests/audio_tests/recordings
    python scripts/check_asr.py path/to/file.m4a --language hi
    python scripts/check_asr.py --model base --only GH_TEST_001

If a verified transcript exists in tests/audio_tests/reference_transcripts/<name>.txt, the word
error rate and number accuracy are shown too. Results are saved in tests/audio_tests/results/asr.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.stdout.reconfigure(line_buffering=True)  # show each result as soon as it is ready
AUDIO_TESTS = BACKEND / "tests" / "audio_tests"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--only", nargs="*", help="recording names, e.g. GH_TEST_001")
    parser.add_argument("--language", choices=("en", "hi", "ta"), help="default: detect it")
    parser.add_argument("--model", help="default: LOCAL_WHISPER_MODEL (small)")
    parser.add_argument("--beam", type=int)
    args = parser.parse_args()

    from app.services.asr_service import ASRService, ModelUnavailableError
    from app.utils.audio_utils import SUPPORTED_EXTENSIONS
    from app.utils.text_metrics import char_error_rate, number_accuracy, word_error_rate

    files = args.files or sorted(p for p in (AUDIO_TESTS / "recordings").glob("*")
                                 if p.suffix.lower() in SUPPORTED_EXTENSIONS)
    if args.only:
        files = [f for f in files if f.stem in args.only]
    if not files:
        print("No recordings found.")
        return 1

    service = ASRService(model_name=args.model, beam_size=args.beam)
    try:
        service.load()
    except ModelUnavailableError as exc:
        print(f"ERROR: {exc}")
        return 1
    print(f"Whisper {service.model_name} | CPU INT8 | beam {service.beam_size} | "
          f"{service.cpu_threads} threads | loaded in {service.load_ms / 1000:.1f} s")

    out_dir = AUDIO_TESTS / "results" / "asr"
    out_dir.mkdir(parents=True, exist_ok=True)
    failed = 0
    for path in files:
        print(f"\nFile:       {path.name}")
        try:
            r = service.transcribe(path, language=args.language)
        except Exception as exc:  # one bad file must not stop the rest
            failed += 1
            print(f"ERROR:      {type(exc).__name__}: {exc}")
            continue
        print(f"Language:   {r.language} ({r.language_probability:.0%}{'' if args.language is None else ', chosen by you'})")
        print(f"Time:       {r.asr_ms / 1000:.1f} s for {r.audio_duration_sec:.0f} s of audio ({r.real_time_factor}x real time)")
        print(f"Transcript: {r.text}")
        if r.uncertain_words:
            print("Check:      " + ", ".join(f"{w.text} ({w.start:.0f}s)" for w in r.uncertain_words))
        for warning in r.warnings:
            print(f"WARNING:    {warning}")
        record = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **r.model_dump()}
        reference = AUDIO_TESTS / "reference_transcripts" / f"{path.stem}.txt"
        if reference.exists():
            ref = reference.read_text(encoding="utf-8")
            record["scores"] = {"word_error_rate": word_error_rate(ref, r.text),
                                "char_error_rate": char_error_rate(ref, r.text), "numbers": number_accuracy(ref, r.text)}
            n = record["scores"]["numbers"]
            print(f"Scores:     word error rate {record['scores']['word_error_rate']:.1%}, "
                  f"numbers {n['correct']}/{n['total']} right"
                  + (f", missing {n['missing']}" if n["missing"] else "") + (f", extra {n['extra']}" if n["extra"] else ""))
        else:
            print("Scores:     none (no verified transcript yet)")
        model_tag = Path(r.model).name.replace("/", "_")
        (out_dir / f"{path.stem}__{model_tag}.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved in {out_dir.relative_to(BACKEND)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
