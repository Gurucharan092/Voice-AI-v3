"""Day-one test: IndicConformer (AI4Bharat, MIT) as it is, on the existing Hindi and Tamil recordings.

    python prototype/compare_indicconformer.py [--only GH_TEST_005]

Reads the recordings and the saved results of track 1 and changes neither. Writes to test_results/indicconformer/.
Needs: pip install sherpa-onnx, and the two models in models/ (see documentation).
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PROJECT = HERE.parents[1]
BACKEND = PROJECT / "backend"
sys.path.insert(0, str(BACKEND))
from app.services.asr_service import _speech_spans, join_spans, split_long  # noqa: E402  reused, not copied
from app.utils.audio_utils import load_audio  # noqa: E402
from app.utils.text_metrics import number_accuracy  # noqa: E402

TESTS = BACKEND / "tests" / "audio_tests"
# Numbers spoken. 005: BP and SpO2 checked by ear by the speaker. 010: both models heard 102 and 108. Others: the list that was read or described
SPOKEN = {"GH_TEST_002": ("hi", "50 40 140 80 105 25 150 92 13"), "GH_TEST_011": ("hi", "52 30 160 95 92 98 95 210 15"),
          "GH_TEST_005": ("ta", "43 32 104 86 102 19 94 46 16"), "GH_TEST_006": ("ta", "28 20 118 74 124 26 97 8"),
          "GH_TEST_010": ("ta", "52 30 160 95 95 210 102 108 15")}


def recognizer(language: str, threads: int):
    import sherpa_onnx

    m = HERE / "models" / f"indicconformer-{language}"
    if language == "ta":
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(m / "encoder.int8.onnx"), decoder=str(m / "decoder.int8.onnx"), joiner=str(m / "joiner.int8.onnx"),
            tokens=str(m / "tokens.txt"), num_threads=threads, model_type="nemo_transducer")
    return sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(m / "model.int8.onnx"), tokens=str(m / "tokens.txt"), num_threads=threads)


def hear(rec, samples, pieces) -> str:
    out = []
    for a, b in pieces:
        s = rec.create_stream()
        s.accept_waveform(16000, samples[int(a * 16000):int(b * 16000)])
        rec.decode_stream(s)
        out.append(s.result.text.strip())
    return " ".join(x for x in out if x)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--only", nargs="*")
    p.add_argument("--threads", type=int, default=4)
    args = p.parse_args()
    out = HERE / "test_results" / "indicconformer"
    out.mkdir(parents=True, exist_ok=True)
    loaded = {}
    for name, (language, numbers) in SPOKEN.items():
        if args.only and name not in args.only:
            continue
        path = next((TESTS / "recordings").glob(f"{name}.*"))
        audio = load_audio(path)
        if language not in loaded:
            at = time.perf_counter()
            loaded[language] = recognizer(language, args.threads)
            print(f"\n[{language} model loaded in {time.perf_counter() - at:.1f} s]")
        speech = _speech_spans(audio.samples)
        old = json.loads((TESTS / "results" / "pipeline" / f"{name}.json").read_text(encoding="utf-8"))["transcript"]
        result = {"recording": name, "language": language, "spoken_numbers": numbers, "audio_sec": audio.duration_sec,
                  "today": {"model": old["model"], "ms": old["asr_ms"], "text": old["text"], "numbers": number_accuracy(numbers, old["text"])}}
        print(f"\n{'=' * 80}\n{name} ({language}, {audio.duration_sec:.0f} s)\nTODAY {old['asr_ms'] / 1000:.1f} s  numbers {result['today']['numbers']['correct']}/{result['today']['numbers']['total']}\n{old['text']}")
        for seconds in (8, 12, 20):
            pieces = join_spans(split_long(speech, audio.samples, seconds), seconds, len(audio.samples) / 16000)
            at = time.perf_counter()
            text = hear(loaded[language], audio.samples, pieces)
            ms = int((time.perf_counter() - at) * 1000)
            score = number_accuracy(numbers, text)
            result[f"indicconformer_{seconds}s"] = {"ms": ms, "text": text, "numbers": score}
            print(f"INDICCONFORMER pieces of {seconds} s: {ms / 1000:.1f} s  numbers {score['correct']}/{score['total']} missing {score['missing']} extra {score['extra']}\n{text}")
        (out / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
