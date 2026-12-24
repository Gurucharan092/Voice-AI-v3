"""Run recordings through the complete local pipeline and print each draft report.

    python scripts/check_pipeline.py                      # every file in tests/audio_tests/recordings
    python scripts/check_pipeline.py --only GH_TEST_001

Uses a temporary database and media folder, so no case is created in the app.
Results are saved in tests/audio_tests/results/pipeline.
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
AUDIO_TESTS = BACKEND / "tests" / "audio_tests"
os.chdir(BACKEND)
sys.path.insert(0, str(BACKEND))
sys.stdout.reconfigure(line_buffering=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="*", help="recording names, e.g. GH_TEST_001")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/check.db"
        os.environ["MEDIA_DIR"] = f"{tmp}/media"
        from app.db import get_engine, init_db
        from app.services.handover_service import process_recording
        from app.services.llm_service import get_llm_service
        from app.utils.audio_utils import SUPPORTED_EXTENSIONS

        init_db()
        state = get_llm_service().status()
        print(f"Language model: {state['model']} - {state['detail']}")
        files = sorted(p for p in (AUDIO_TESTS / "recordings").glob("*") if p.suffix.lower() in SUPPORTED_EXTENSIONS
                       and (not args.only or p.stem in args.only))
        out = AUDIO_TESTS / "results" / "pipeline"
        out.mkdir(parents=True, exist_ok=True)
        failed = 0 if files else 1
        for path in files:
            print(f"\n{'=' * 70}\n{path.name}")
            try:
                d = process_recording(path.read_bytes(), path.name)
            except Exception as exc:  # one bad file must not stop the rest
                failed += 1
                print(f"ERROR: {type(exc).__name__}: {exc}")
                continue
            t = d.timings
            print(f"Heard ({d.transcript.language}): {d.transcript.text}\n\n{d.report.text}\n")
            if d.transcript.english_text:
                print(f"Second listen, in English ({d.transcript.second_listen_ms / 1000:.1f} s): {d.transcript.english_text}\n")
            if d.extraction_error:
                print(f"LANGUAGE MODEL PROBLEM: {d.extraction_error}")
            print(f"Needs a decision: {', '.join(d.needs_review) or 'nothing'}")
            print(f"Time: speech {t.asr_ms / 1000:.1f} s, language model {t.llm_ms / 1000:.1f} s, total {t.total_ms / 1000:.1f} s "
                  f"for {d.transcript.audio_duration_sec:.0f} s of audio. Slowest: {t.slowest}. Memory: {d.peak_memory_mb} MB")
            (out / f"{path.stem}.json").write_text(d.model_dump_json(indent=2), encoding="utf-8")
        get_engine().dispose()
    print(f"\nSaved in {out.relative_to(BACKEND)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
