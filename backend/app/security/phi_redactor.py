"""Pre-LLM PHI redactor (DPDP Act 2023 data-minimisation).

Deterministic regex masking of direct identifiers only: Indian mobile numbers, 12-digit
Aadhaar-style IDs, e-mail addresses and explicitly introduced names. Clinical content
(BP 140/90, HR, SpO2, RR, temperature, glucose, age, ETA, minutes) is never touched:
phone and ID patterns require 10 / 12 digit runs that vitals never form, and name capture
stops at clinical or number words.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

TOKENS = {
    "phone": "[REDACTED_PHONE]",
    "id": "[REDACTED_ID]",
    "email": "[REDACTED_EMAIL]",
    "name": "[REDACTED_NAME]",
}

# 12-digit Aadhaar / ID: 1234 5678 9012, 1234-5678-9012, 123456789012 (not part of a longer run)
_ID_RE = re.compile(r"(?<![\d+])(?<!\d\.)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d|\.\d)")
# Indian mobile: optional +91 / 91 / 0, then 6-9 and 9 more digits (98765 43210 allowed).
# Applied before the ID pattern so "+919876543210" is read as a phone, not a 12-digit ID.
# Boundaries: no digit (or "digit.") on either side, but a sentence-ending full stop is fine.
_PHONE_RE = re.compile(r"(?<!\d)(?<!\d\.)(?:(?:\+|00)?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?!\d|\.\d)")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Explicit name cues (English, romanised Hindi / Tamil)
_NAME_CUE_RE = re.compile(
    r"\b(patient'?s? name is|patient name|name of the patient is|my name is|his name is|her name is|"
    r"the name is|name is|mera naam|naam|en peyar|peyar)\s*[:\-]?\s+",
    re.IGNORECASE,
)
_NAME_WORD_RE = re.compile(r"[A-Za-zऀ-ॿ஀-௿][A-Za-zऀ-ॿ஀-௿.'-]*")
# Words that end a captured name (clinical, numeric, connective, code-switch particles)
_NAME_STOP = {
    "a", "an", "the", "and", "is", "was", "he", "she", "they", "age", "aged", "years", "year", "yrs",
    "yr", "old", "male", "female", "man", "woman", "boy", "girl", "patient", "with", "has", "having",
    "bp", "hr", "pulse", "spo2", "sats", "rr", "temp", "sugar", "glucose", "eta", "minutes", "min",
    "chest", "pain", "breathing", "unconscious", "conscious", "alert", "hai", "he", "irukku", "iruku",
    "aanu", "ji", "sir", "madam", "doctor", "from", "at", "in", "on", "to", "of", "for", "who", "came",
    "complaining", "c/o", "history", "since", "today", "now",
}


@dataclass
class RedactionResult:
    redacted_text: str
    redactions_count: int
    redacted_types: list[str] = field(default_factory=list)
    before_after_preview: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "redacted_text": self.redacted_text,
            "redactions_count": self.redactions_count,
            "redacted_types": self.redacted_types,
            "before_after_preview": self.before_after_preview,
        }


def _mask_names(text: str) -> tuple[str, int]:
    out: list[str] = []
    pos = 0
    count = 0
    for cue in _NAME_CUE_RE.finditer(text):
        if cue.start() < pos:
            continue
        cursor = cue.end()
        words_end = cursor
        taken = 0
        while taken < 3:
            m = _NAME_WORD_RE.match(text, cursor)
            if not m or m.group(0).lower().strip(".'-") in _NAME_STOP:
                break
            words_end = m.end()
            taken += 1
            gap = re.match(r"[ ]+", text[words_end:])
            if not gap:
                break
            cursor = words_end + gap.end()
        if taken == 0:
            continue
        out.append(text[pos:cue.end()])
        out.append(TOKENS["name"])
        pos = words_end
        count += 1
    out.append(text[pos:])
    return "".join(out), count


def _preview(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def redact_phi(text: str | None) -> RedactionResult:
    """Mask direct identifiers; leave every clinical value untouched."""
    original = text or ""
    redacted = original
    types: list[str] = []
    total = 0
    for kind, pattern in (("phone", _PHONE_RE), ("id", _ID_RE), ("email", _EMAIL_RE)):
        redacted, n = pattern.subn(TOKENS[kind], redacted)
        if n:
            total += n
            types.append(kind)
    redacted, n = _mask_names(redacted)
    if n:
        total += n
        types.append("name")
    return RedactionResult(
        redacted_text=redacted,
        redactions_count=total,
        redacted_types=types,
        before_after_preview={"before": _preview(original), "after": _preview(redacted)},
    )
