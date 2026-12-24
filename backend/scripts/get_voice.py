"""Download a Piper voice into PIPER_VOICE_DIR (default backend/models/piper). Needed once.

    python scripts/get_voice.py                        # the English voice from the settings
    python scripts/get_voice.py hi_IN-rohan-medium     # read its .MODEL_CARD licence before using it
"""

import io
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# GitHub copies of the official Piper voices, each with its licence card
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-{name}.tar.bz2"


def main() -> int:
    import httpx

    from app.services.tts_service import TTSService

    service = TTSService()
    service.voice_dir.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or [service.voices["en"]]:
        if service.has_voice(name):
            print(f"{name}: already downloaded")
            continue
        print(f"{name}: downloading (about 65 MB)", flush=True)
        try:
            response = httpx.get(URL.format(name=name), follow_redirects=True, timeout=120).raise_for_status()
        except httpx.HTTPError as exc:
            print(f"ERROR: could not download {name}: {exc}")
            return 1
        wanted = {f"{name}.onnx": f"{name}.onnx", f"{name}.onnx.json": f"{name}.onnx.json", "MODEL_CARD": f"{name}.MODEL_CARD"}
        with tarfile.open(fileobj=io.BytesIO(response.content)) as archive:
            for member in archive:
                target = wanted.get(Path(member.name).name)
                if target and member.isfile():  # saved under our own file name, never a path from the archive
                    (service.voice_dir / target).write_bytes(archive.extractfile(member).read())
        if not service.has_voice(name):
            print(f"ERROR: {name} is incomplete")
            return 1
        print(f"{name}: ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
