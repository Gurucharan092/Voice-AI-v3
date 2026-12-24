"""Builds app/www from the tested phone page (phone_test/site) and the four speech models. Nothing in the page is changed here:
the page itself knows when it runs inside the app (window.Capacitor). Run: python3 make_www.py (it also updates the Android app's copy).

The models are copied only when they changed (they are 640 MB). Test pages and test recordings are left out.
"""
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent / "phone_test" / "site"
MODELS = HERE.parent / "models"
WWW = HERE / "www"
SKIP = {"rec", "gpu.html", "speed.html", "worker.mjs", "clips.json"}  # test pages and recordings, not part of the app
# The phone page asks for models/<language>/<file>; on the Mac, serve.py maps these to the model folders
MODEL_FILES = {
    "ta": ("indicconformer-ta", ["encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "LICENSE", "CREDITS"]),
    "hi": ("indicconformer-hi", ["model.int8.onnx", "tokens.txt"]),
    "te": ("indicconformer-te", ["model.int8.onnx", "vocab.txt", "README.md"]),
    "en": ("parakeet-en", ["model.int8.onnx", "tokens.txt", "CREDITS"]),
}


def same(a: Path, b: Path) -> bool:
    return b.exists() and a.stat().st_size == b.stat().st_size and int(a.stat().st_mtime) <= int(b.stat().st_mtime)


def copy(a: Path, b: Path) -> None:
    if not same(a, b):
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(a, b)


for f in SITE.rglob("*"):
    rel = f.relative_to(SITE)
    if f.is_file() and rel.parts[0] not in SKIP:
        copy(f, WWW / rel)
for language, (folder, files) in MODEL_FILES.items():
    for name in files:
        copy(MODELS / folder / name, WWW / "models" / language / name)
size = sum(f.stat().st_size for f in WWW.rglob("*") if f.is_file())
print(f"www ready: {size / 1e6:.0f} MB")
# The Android app reads its page from android/app/src/main/assets/public. "npx cap sync" would copy it there too, but needs
# Node 24 on the Mac; this does the same copy (only what changed), so Android Studio's Run is all that is needed.
PUBLIC = HERE / "android" / "app" / "src" / "main" / "assets" / "public"
if PUBLIC.parent.exists():
    for f in WWW.rglob("*"):
        if f.is_file():
            copy(f, PUBLIC / f.relative_to(WWW))
    print("Android app updated: in Android Studio, press Run")
