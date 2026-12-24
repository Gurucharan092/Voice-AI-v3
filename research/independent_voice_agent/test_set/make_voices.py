"""Turns the written test handovers into speech, once, with Microsoft's free online voices (edge-tts). Test data only: these voices
are never used to train anything and nothing online is part of the app. Run it on the Mac (it needs the internet):

    backend/.venv/bin/pip install edge-tts
    backend/.venv/bin/python research/independent_voice_agent/test_set/make_voices.py

It writes research/independent_voice_agent/test_set/voices/<id>.mp3 and skips files that are already there.
"""
import asyncio
import json
from pathlib import Path

import edge_tts

HERE = Path(__file__).resolve().parent
OUT = HERE / "voices"


async def main():
    OUT.mkdir(exist_ok=True)
    scripts = json.loads((HERE / "written_scripts.json").read_text(encoding="utf-8"))
    for n, (name, s) in enumerate(scripts.items(), 1):
        target = OUT / f"{name}.mp3"
        if target.exists() and target.stat().st_size > 1000:
            continue
        for attempt in range(3):
            try:
                await edge_tts.Communicate(s["text"], s["voice"], rate="+8%").save(str(target))
                break
            except Exception as e:  # a dropped connection: try again
                print(f"  {name}: {e} (try {attempt + 1} of 3)")
                await asyncio.sleep(3)
        print(f"{n}/{len(scripts)} {name}")
    print(f"Done: {len(list(OUT.glob('*.mp3')))} files in {OUT}")


asyncio.run(main())
