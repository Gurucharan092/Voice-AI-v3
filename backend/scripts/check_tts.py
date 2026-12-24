"""Speak one confirmation message with the local Piper voice and report the time it took."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
MESSAGE = ("Patient information has been recorded. "
           "Please review the extracted details before sending the handover.")


def main() -> int:
    from app.services.tts_service import TTSError, TTSService

    service = TTSService()
    for language, state in service.status().items():
        print(f"{language}: {state['voice'] or 'no voice set up'} ({'ready' if state['available'] else 'not available'})")
    try:
        for run in ("first run (loads the voice)", "second run"):
            r = service.generate(MESSAGE)
            print(f"{run}: {r.tts_ms} ms for {r.audio_duration_sec} s of speech -> {r.audio_path}")
    except TTSError as exc:
        print(f"ERROR: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
