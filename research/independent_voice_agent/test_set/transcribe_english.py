"""English test recordings through Parakeet CTC (the English model planned for the phone), two listens: 12 s and 20 s pieces."""
import json, sys, time, wave
from pathlib import Path
import numpy as np
import sherpa_onnx

HERE = Path(__file__).resolve().parent
M = HERE.parent / "models" / "parakeet-en"
rec = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(M / "model.int8.onnx"), tokens=str(M / "tokens.txt"), num_threads=1)
out_file, files = Path(sys.argv[1]), sys.argv[2:]
out = json.loads(out_file.read_text()) if out_file.exists() else {}
stop = time.time() + 150
for f in files:
    name = Path(f).stem
    if name in out or time.time() > stop:
        continue
    w = wave.open(f)
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    listens = []
    for size in (12, 20):
        texts = []
        for s in range(0, len(a), 16000 * size):
            st = rec.create_stream(); st.accept_waveform(16000, a[s:s + 16000 * size]); rec.decode_stream(st); texts.append(st.result.text.strip())
        listens.append(" ".join(t for t in texts if t))
    out[name] = {"first": listens[0], "second": listens[1], "audio_sec": round(len(a) / 16000, 1)}
    out_file.write_text(json.dumps(out, indent=1, ensure_ascii=False))
print(len(out))
