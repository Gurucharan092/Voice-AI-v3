"""Joins the written handovers' right answers with what the speech models heard: test_set/written_set.json (or another model's texts)."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
keys = json.loads((HERE / "written_keys.json").read_text(encoding="utf-8"))
swap = dict(a.split("=") for a in sys.argv[1:])  # e.g. hi=written_texts_hi_only.json
out = []
for lang in ("ta", "hi", "te", "en"):
    texts = json.loads((HERE / swap.get(lang, f"written_texts_{lang}.json")).read_text(encoding="utf-8"))
    out += [dict(k, texts=[texts[k["id"]]["first"], texts[k["id"]]["second"]]) for k in keys if k["language"] == lang and k["id"] in texts]
name = "written_set.json" if not swap else "written_set_" + "_".join(f"{k}-{Path(v).stem}" for k, v in swap.items()) + ".json"
(HERE / name).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(name, len(out))
