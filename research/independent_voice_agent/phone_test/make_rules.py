"""Packs the app's own checks for the phone page: reads backend/app, changes only the copy, writes site/rules.zip.

The spelling fixes that waited in prototype/proposed_app_fixes were approved and applied to the app on 21 December 2026.
"""
import os
import runpy
import shutil
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
FILES = ("app/utils/fact_check.py", "app/utils/number_words.py", "app/utils/not_given.py", "app/schemas/handover.py")

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    for f in FILES:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(PROJECT / "backend" / f, root / f)
    for p in ("app", "app/utils", "app/schemas"):
        (root / p / "__init__.py").write_text("")
    back = os.getcwd()
    os.chdir(root)
    os.chdir(back)
    for f in (HERE / "rules" / "pydantic.py", HERE / "rules" / "phone_rules.py", HERE.parent / "prototype" / "spellings.py"):
        shutil.copy(f, root)
    with zipfile.ZipFile(HERE / "site" / "rules.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.rglob("*.py")):
            z.write(p, p.relative_to(root))
print("site/rules.zip written")
