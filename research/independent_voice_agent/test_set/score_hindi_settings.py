"""Scores each Hindi listening setting (test_set/hindi_settings.mjs output) on the real Hindi recordings with the same scorer."""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import report, score  # noqa: E402

texts = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
keys = {k["id"]: k for k in json.loads((HERE / "real_keys.json").read_text(encoding="utf-8"))}
by_file = {f"HI-{i}": next(k for k in keys if k.startswith(f"hi HI-{i} ")) for i in range(1, 6)}
by_file.update({k: k for k in keys if k.startswith("2026") and keys[k]["language"] == "hi"})
for margin in (0, 1, 2, 4):
    for second in ("second20", "second12"):
        chosen = [dict(keys[by_file[f]], texts=[t[f"first_m{margin}"], t[f"{second}_m{margin}"]]) for f, t in texts.items() if f in by_file]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(chosen, tmp, ensure_ascii=False)
        total, wrong = score(tmp.name)
        line = [l for l in report(total).splitlines() if l.startswith("hi ")][0]
        print(f"margin {margin}, {second}: {line[3:]} | {len(chosen)} recordings")
        for w in wrong:
            print("    ", w)
