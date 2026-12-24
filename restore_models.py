"""Rebuilds the large model files after cloning (GitHub refuses files over 100 MB, so they are stored in parts).

Run once from the project folder:  python restore_models.py
Safe to run again: files that are already correct are skipped. Needs only Python 3.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PARTS = ROOT / "model_parts"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    failed = 0
    for m in json.loads((PARTS / "manifest.json").read_text(encoding="utf-8")):
        out = ROOT / m["path"]
        if out.exists() and out.stat().st_size == m["size"] and sha256(out) == m["sha256"]:
            print("already there ", m["path"])
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp")
        h = hashlib.sha256()
        with tmp.open("wb") as w:
            for part in m["parts"]:
                with (PARTS / part).open("rb") as f:
                    while chunk := f.read(1 << 20):
                        h.update(chunk)
                        w.write(chunk)
        if h.hexdigest() != m["sha256"]:
            tmp.unlink()
            failed += 1
            print("FAILED        ", m["path"], "- a part is damaged or missing; run: git checkout -- model_parts")
            continue
        tmp.replace(out)
        print("restored      ", m["path"])
    print("Done." if not failed else f"{failed} file(s) failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
