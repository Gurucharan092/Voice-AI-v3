"""Run IndicConformer on a new recording in recordings/, against the answers saved in expected_outputs/.

    python prototype/run_new_recording.py GH_TEST_012 ta

Pieces of 12 s is the setting fixed before the recording was made. 8 and 20 s are shown for information only.
"""
import json
import sys
import time

import compare_indicconformer as c
from app.utils.fact_check import check_extraction

name, language = sys.argv[1], sys.argv[2]
want = json.loads((c.HERE / "expected_outputs" / f"{name}_{language}.json").read_text(encoding="utf-8"))
audio = c.load_audio(next((c.HERE / "recordings").glob(f"{name}.*")))
speech = c._speech_spans(audio.samples)
rec = c.recognizer(language, 4)
result = {"recording": name, "language": language, "audio_sec": audio.duration_sec, "spoken_numbers": want["spoken_numbers"]}
for seconds in (12, 8, 20):
    pieces = c.join_spans(c.split_long(speech, audio.samples, seconds), seconds, len(audio.samples) / 16000)
    at = time.perf_counter()
    text = c.hear(rec, audio.samples, pieces)
    ms = int((time.perf_counter() - at) * 1000)
    score = c.number_accuracy(want["spoken_numbers"], text)
    result[f"indicconformer_{seconds}s"] = {"ms": ms, "pieces": pieces, "text": text, "numbers": score}
    print(f"\n{seconds} s pieces: {ms / 1000:.1f} s  {score}\n{text}")
data, fields = check_extraction({}, result["indicconformer_12s"]["text"])
result["rules_only_12s"] = {"data": data.model_dump(mode="json"), "fields": json.loads(json.dumps(fields, default=lambda o: o.model_dump(mode="json") if hasattr(o, "model_dump") else str(o)))}
print("\nRULES ONLY, NO LLAMA"); print(json.dumps(result["rules_only_12s"], ensure_ascii=False, indent=1)[:6000])
out = c.HERE / "test_results" / "indicconformer" / f"{name}.json"
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
