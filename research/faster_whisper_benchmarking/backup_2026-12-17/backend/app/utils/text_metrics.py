"""Word / character error rate and number accuracy against a human-verified transcript."""

from __future__ import annotations

import re
from collections import Counter
from typing import Sequence

from app.utils.number_words import convert_numbers

_CONTRACTIONS = {"he's": "he is", "she's": "she is", "it's": "it is", "we're": "we are", "we've": "we have",
                 "i'm": "i am", "they're": "they are", "don't": "do not", "isn't": "is not"}


def normalise(text: str) -> str:
    """Remove differences that are only spelling style: case, punctuation, %, mg, "he's", number words."""
    t = text.lower().replace("’", "'")
    for short, full in _CONTRACTIONS.items():
        t = re.sub(rf"\b{short}\b", full, t)
    t = convert_numbers(t)[0]
    t = t.replace("%", " percent ")
    t = re.sub(r"(\d)\s*mg\b", r"\1 milligrams", t)
    t = re.sub(r"(\d{2,3})\s*/\s*(\d{2,3})", r"\1 over \2", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)|[^\w\s.ऀ-ॿ஀-௿]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _distance(a: Sequence[str], b: Sequence[str]) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def word_error_rate(reference: str, heard: str) -> float:
    r, h = normalise(reference).split(), normalise(heard).split()
    return round(_distance(r, h) / max(1, len(r)), 4)


def char_error_rate(reference: str, heard: str) -> float:
    r, h = normalise(reference), normalise(heard)
    return round(_distance(r, h) / max(1, len(r)), 4)


def _numbers(text: str) -> Counter:
    t = re.sub(r"\bsp\s*o\s*(?:2|two)\b", "spo", normalise(text))
    return Counter(re.findall(r"\d+(?:\.\d+)?", t))


def number_accuracy(reference: str, heard: str) -> dict:
    """How many of the spoken numbers came out right, which are missing and which were added."""
    r, h = _numbers(reference), _numbers(heard)
    total, right = sum(r.values()), sum((r & h).values())
    return {"correct": right, "total": total, "accuracy": round(right / total, 4) if total else None,
            "missing": sorted((r - h).elements(), key=float), "extra": sorted((h - r).elements(), key=float)}
