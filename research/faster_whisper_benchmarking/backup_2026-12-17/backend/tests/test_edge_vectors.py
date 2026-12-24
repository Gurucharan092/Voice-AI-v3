"""shared/edge_vectors.json must match what the Python code does today: the phone's on-device
fallback (frontend/src/lib/edge, checked by `npm run test:edge`) is tested against this file.
If this fails after a parser / scoring change, run `python scripts/make_edge_vectors.py`."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_edge_vectors_are_up_to_date():
    spec = importlib.util.spec_from_file_location("make_edge_vectors", ROOT / "backend" / "scripts" / "make_edge_vectors.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stored = json.loads((ROOT / "shared" / "edge_vectors.json").read_text(encoding="utf-8"))
    fresh = json.loads(json.dumps(module.build(), ensure_ascii=False))
    assert len(stored) == len(fresh) >= 90
    for old, new in zip(stored, fresh):
        assert old == new, f"{new['name']} changed: run python scripts/make_edge_vectors.py"
