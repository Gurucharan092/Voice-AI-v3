"""How fast (and how right) is this computer's own Whisper? Run it once before relying on it.

    cd backend
    py scripts/bench_local_whisper.py                      # model and settings from .env
    py scripts/bench_local_whisper.py --model small --beam 5
    py scripts/bench_local_whisper.py --clips EN-01 TA-01 HI-01

Uses the same decoding, prompt and settings as the app (app/asr.py) on the test clips in
test-audio/clips, and prints the time per clip next to the reference transcript. The first run
downloads the model (large-v3-turbo is about 1.6 GB).
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)  # so backend/.env is read


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", help="override LOCAL_WHISPER_MODEL, e.g. large-v3-turbo or small")
    parser.add_argument("--beam", type=int, help="override LOCAL_WHISPER_BEAM_SIZE (1 = fastest)")
    parser.add_argument("--threads", type=int, help="override LOCAL_WHISPER_CPU_THREADS")
    parser.add_argument("--clips", nargs="*", default=["EN-01", "TA-01", "HI-01", "OM-01"])
    args = parser.parse_args()
    if args.model:
        os.environ["LOCAL_WHISPER_MODEL"] = args.model
    if args.beam:
        os.environ["LOCAL_WHISPER_BEAM_SIZE"] = str(args.beam)
    if args.threads:
        os.environ["LOCAL_WHISPER_CPU_THREADS"] = str(args.threads)
    os.environ["ENABLE_LOCAL_ASR_FALLBACK"] = "true"

    from app import asr
    from app.config import get_settings

    get_settings.cache_clear()
    s = get_settings()
    print(f"Model {s.local_whisper_model} | beam {asr.local_whisper_beam_size()} | "
          f"{asr.local_whisper_threads()} CPU threads (of {os.cpu_count()})")
    t0 = time.perf_counter()
    asr._get_local_whisper_model(s.local_whisper_model)
    print(f"Loaded in {time.perf_counter() - t0:.1f} s\n")

    cases = {c["id"]: c for c in json.loads((ROOT / "test-audio" / "cases.json").read_text(encoding="utf-8"))}
    total_audio = total_time = 0.0
    # WAV copies need no audio library (PyAV can be blocked by Windows Smart App Control)
    use_wav = not asr._pyav_usable()
    if use_wav:
        print("PyAV is not usable here: benchmarking the WAV copies in test-audio/clips-wav\n")
    for clip_id in args.clips:
        path = ROOT / "test-audio" / ("clips-wav" if use_wav else "clips") / f"{clip_id}.{'wav' if use_wav else 'mp3'}"
        if not path.exists():
            print(f"{clip_id}: no such clip ({path.name})")
            continue
        audio_sec = len(asr._decode_audio_16k(str(path))) / asr.WHISPER_SAMPLE_RATE
        t0 = time.perf_counter()
        result = asr._call_local_faster_whisper(path.read_bytes(), path.suffix)
        took = time.perf_counter() - t0
        total_audio += audio_sec
        total_time += took
        print(f"{clip_id}: {took:.1f} s for {audio_sec:.0f} s of audio ({result.language})")
        print(f"  heard: {result.transcript}")
        if clip_id in cases:
            print(f"  said:  {cases[clip_id]['transcript']}")
    if total_audio:
        print(f"\nAbout {total_time / total_audio * 20:.1f} s for a 20 s handover with these settings.")
        print("Too slow? Try --beam 1, more --threads, or --model small.")


if __name__ == "__main__":
    main()
