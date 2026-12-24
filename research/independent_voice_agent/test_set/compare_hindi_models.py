"""Current Hindi model (22-language file, Hindi part) against the Hindi-only model, on the same real Hindi recordings, same listening."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import report, score  # noqa: E402

keys = {k["id"]: k for k in json.loads((HERE / "real_keys.json").read_text(encoding="utf-8"))}
name = {f"HI-{i}": next(k for k in keys if k.startswith(f"hi HI-{i} ")) for i in range(1, 6)}
name.update({k: k for k in keys if k.startswith("2026") and keys[k]["language"] == "hi"})
current = json.loads((HERE.parent / "test_results" / "hindi_settings_2026-12-22.json").read_text(encoding="utf-8"))
only = json.loads((HERE.parent / "test_results" / "hindi_only_model_real_2026-12-22.json").read_text(encoding="utf-8"))
for label, texts in (("current (22-language file)", {f: [t["first_m0"], t["second20_m0"]] for f, t in current.items()}),
                     ("Hindi-only model", {f: [t["first"], t["second"]] for f, t in only.items()})):
    chosen = [dict(keys[name[f]], texts=t) for f, t in texts.items() if f in name and f in only]
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(chosen, tmp, ensure_ascii=False)
    total, wrong = score(tmp.name)
    print(label, len(chosen), "recordings")
    print("\n".join("   " + l for l in report(total).splitlines() if l.startswith("hi")))
    for w in wrong:
        print("     ", w)
