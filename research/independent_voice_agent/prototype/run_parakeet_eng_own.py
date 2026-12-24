"""Guru's own English recordings ENG-1..3 (22 December) through Parakeet CTC and TDT. Research only."""
import json, subprocess, time
from pathlib import Path
import numpy as np
import sherpa_onnx

HERE = Path(__file__).resolve().parent
M = HERE.parent / "models"
REC = HERE.parent / "recordings"
ctc = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(M / "parakeet-en" / "model.int8.onnx"), tokens=str(M / "parakeet-en" / "tokens.txt"), num_threads=2)
t = M / "parakeet-en-tdt"
tdt = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=str(t / "encoder.int8.onnx"), decoder=str(t / "decoder.int8.onnx"), joiner=str(t / "joiner.int8.onnx"),
                                                    tokens=str(t / "tokens.txt"), model_type="nemo_transducer", num_threads=2)
out = {}
for n in (1, 2, 3):
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(REC / f"ENG-{n}.m4a"), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    out[f"ENG-{n}"] = {"audio_sec": round(len(a) / 16000, 1)}
    for name, rec in (("ctc", ctc), ("tdt", tdt)):
        t0, texts = time.perf_counter(), []
        for s in range(0, len(a), 16000 * 20):
            st = rec.create_stream(); st.accept_waveform(16000, a[s:s + 16000 * 20]); rec.decode_stream(st); texts.append(st.result.text.strip())
        out[f"ENG-{n}"][name] = " ".join(texts); out[f"ENG-{n}"][name + "_sec"] = round(time.perf_counter() - t0, 1)
    print(f"ENG-{n}", out[f"ENG-{n}"])
(HERE.parent / "test_results" / "parakeet" / "english_own_2026-12-22.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
