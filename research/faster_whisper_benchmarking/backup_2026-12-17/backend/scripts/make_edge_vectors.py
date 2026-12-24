"""Writes shared/edge_vectors.json: what the backend's deterministic path makes of each transcript.

The phone runs a TypeScript copy of the same path (frontend/src/lib/edge/) when the AI keys or the
data connection fail. `npm run test:edge` checks the copy against this file, and
backend/tests/test_edge_vectors.py checks the file is up to date, so the two can never drift apart.

Run from backend/:  python scripts/make_edge_vectors.py
"""

import csv
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from app.extract import _rule_based_fallback_parse, normalize_transcript, validate_and_sanitize_atmist  # noqa: E402
from app.readback import build_readback  # noqa: E402
from app.scoring.esi import compute_esi  # noqa: E402
from app.scoring.news2 import compute_news2  # noqa: E402
from app.sms import encode_sms_packet  # noqa: E402

OUT = ROOT / "shared" / "edge_vectors.json"

# Shapes the corpus below does not cover: Tamil script, Devanagari, number words, unit edge cases
EXTRA = [
    "48 வயது ஆண், நெஞ்சு வலி 30 நிமிடம், பிபி 90 பை 60, பல்ஸ் 118, ஆஸ்பிரின் கொடுத்துட்டோம்",
    "60 साल महिला, सीने में दर्द, बीपी 150 by 90, पल्स 104, 10 मिनट में पहुंचेंगे",
    "BP thonnooru by aruvathu, sugar 250, pulse pachas",
    "pulse one hundred eighteen, BP one hundred and ten by seventy, SpO2 ninety four",
    "SpO2 90 5 minutes-la vandhuduvom",
    "BP 130 by 80 5 minutes la varuvom",
    "pulse 90 2 hours-aa irukku",
    "70 to female, postictal seizure, responds only to voice",
    "BP 10 to by 68, pulse 108, referred to hospital, 5 to 10 minutes",
    "48 year old male, severe chest pain. BP 90 X 60, Pulse 118, Spo 2S 94 Aspirin given. We will reach by 7 minutes.",
    "age 45 BP 950 HR 120 SpO2 105 RR 18",
    "25 male motorcycle accident bleeding BP 84 by 50 pulse 128 SpO2 91 oxygen started",
    "70 male, hypoglycemia, AVPU pain, sugar 48, dextrose given",
    "67 male, behoshi, pain pe respond karta hai",
    "35 female fever temperature 102 pulse 110 room air RR 22, allergic to penicillin",
    "62 female fits vandhuchu 10 minutes munnadi, drowsy-aa irukkanga, oxygen 2 liters pottutom, GCS 13",
    "55 male, moochu vida kashtam 2 hours-aa irukku, wheezing, BP 130 by 80, pulse 112, RR 28, SpO2 88, "
    "nebulizer kuduthutom, 5 minutes-la vandhuduvom.",
    "19 male, fracture after fall, alert, BP 122 by 78, no known drug allergies, splint applied",
    "8 year old girl minor cut on hand, alert, pulse 96",
    "unknown male found unresponsive, not breathing, CPR in progress, ETA 4 minutes",
    "okay doctor we are coming",
]


def corpus() -> list[tuple[str, str]]:
    seen: set[str] = set()
    items: list[tuple[str, str]] = []

    def add(name: str, text: str) -> None:
        text = (text or "").strip()
        if text and text not in seen:
            seen.add(text)
            items.append((name, text))

    for case in json.loads((ROOT / "test-audio" / "cases.json").read_text(encoding="utf-8")):
        add(f"case {case['id']}", case["transcript"])
    for path in sorted((ROOT / "test-audio").glob("results*.csv")):
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                add(f"{path.stem} {row['id']}", row.get("transcript", ""))
    for i, text in enumerate(EXTRA, 1):
        add(f"extra {i:02d}", text)
    return items


def vector(name: str, transcript: str, index: int) -> dict:
    normalized = normalize_transcript(transcript)
    parsed = _rule_based_fallback_parse(normalized)
    atmist, flags = validate_and_sanitize_atmist(parsed.model_dump(), normalized)
    news2 = compute_news2(atmist.vitals)
    esi = compute_esi(atmist, news2)
    rb = build_readback(atmist)
    case_id = f"GH-E{index:05X}"
    return {
        "name": name,
        "transcript": transcript,
        "normalized": normalized,
        "atmist": atmist.model_dump(mode="json"),
        "flags": [f.model_dump(mode="json") for f in flags],
        "news2": news2.model_dump(mode="json"),
        "esi": esi.model_dump(mode="json"),
        "readback": rb.model_dump(mode="json") if rb else None,
        "case_id": case_id,
        "packet": encode_sms_packet(atmist, esi.level, case_id),
    }


def build() -> list[dict]:
    return [vector(name, text, i) for i, (name, text) in enumerate(corpus(), 1)]


if __name__ == "__main__":
    vectors = build()
    # One vector per line: small, and a changed vector shows up as a one-line diff
    lines = ",\n".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in vectors)
    OUT.write_text("[\n" + lines + "\n]\n", encoding="utf-8")
    print(f"Wrote {len(vectors)} vectors to {OUT.relative_to(ROOT)}")
