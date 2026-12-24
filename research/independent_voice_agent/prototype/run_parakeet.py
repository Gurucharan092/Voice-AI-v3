"""English speech to text with NVIDIA Parakeet TDT-CTC 110M (int8, sherpa-onnx), the phone candidate for English. Research only.

    python research/independent_voice_agent/prototype/run_parakeet.py
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import sherpa_onnx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
M = HERE.parent / "models" / "parakeet-en"
AUDIO = ROOT / "backend" / "data" / "audio" / "handovers"
RUNS = {"en_001_chest": "HD-4F3A47FD2D/original.m4a", "en_asthma": "HD-E7C3DFEF33/original.webm", "en_ladder": "HD-F0F5CF4EE1/original.webm",
        "en_stroke": "HD-25367B1543/original.webm", "en_chest_not_given": "HD-060738CA7F/original.webm"}

rec = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(M / "model.int8.onnx"), tokens=str(M / "tokens.txt"), num_threads=1)
out = {}
for name, rel in RUNS.items():
    pcm = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(AUDIO / rel), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768
    t0, texts = time.perf_counter(), []
    for s in range(0, len(a), 16000 * 20):  # 20 s pieces, like the phone's second listen
        st = rec.create_stream()
        st.accept_waveform(16000, a[s:s + 16000 * 20])
        rec.decode_stream(st)
        texts.append(st.result.text.strip())
    out[name] = {"text": " ".join(texts), "audio_sec": round(len(a) / 16000, 1), "seconds": round(time.perf_counter() - t0, 1)}
    print(name, out[name]["audio_sec"], "s audio,", out[name]["seconds"], "s:", out[name]["text"])
(HERE.parent / "test_results" / "parakeet" / "english_2026-12-21.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
