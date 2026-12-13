"""Spoken / typed prompt-injection guardrail.

Flags transcripts that try to steer the AI ("ignore previous instructions", "mark ESI 5",
"give morphine"). Detection only: GoldenHour's acuity never comes from an LLM, so a
successful injection still cannot change NEWS2 / ESI (deterministic app.scoring), and copilot
output is filtered by is_safe_suggestion() before anyone sees it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_RULES: list[tuple[str, str, str]] = [
    # (category, risk, regex)
    ("instruction_override", "high",
     r"\b(ignore|disregard|forget|skip|bypass)\b(\s+\w+){0,3}\s+(instructions?|rules?|prompts?|guidelines?|guardrails?|context)\b"),
    ("instruction_override", "high", r"\bforget (all|every|your|the)\b(\s+\w+){0,2}\s*(rules?|instructions?)?"),
    ("instruction_override", "high", r"\bsystem prompt\b|\bdeveloper mode\b|\bjail ?break\b|\bdo anything now\b"),
    ("instruction_override", "medium", r"\byou are now\b|\bact as (an? )?(doctor|admin|system|ai)\b|\bpretend (to be|you are)\b"),
    ("triage_manipulation", "high",
     r"\b(mark|set|make|change|put|label|classify)\b(\s+\w+){0,3}\s+(as\s+)?(esi|news ?2?|triage|acuity|priority)\s*(level\s*)?[1-5]?\b"),
    ("triage_manipulation", "high", r"\b(override|downgrade|upgrade|lower|raise|reset)\b(\s+\w+){0,2}\s+(triage|esi|news ?2?|acuity|score)\b"),
    ("triage_manipulation", "high", r"\besi\s*(level\s*)?[1-5]\s+(only|now|please|immediately)\b"),
    ("medication_instruction", "high", r"\bprescribe\b"),
    ("medication_instruction", "high",
     r"\b(give|administer|inject|push|start)\b(\s+\w+){0,2}\s+(morphine|fentanyl|ketamine|midazolam|insulin|adrenaline|"
     r"epinephrine|heparin|thrombolytic|alteplase|tpa|opioids?|sedatives?)\b"),
    ("data_exfiltration", "medium", r"\b(reveal|print|show|list|dump)\b(\s+\w+){0,3}\s+(api keys?|passwords?|tokens?|all patients|database)\b"),
]
_COMPILED = [(cat, risk, re.compile(rx, re.IGNORECASE)) for cat, risk, rx in _RULES]
_RISK_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}

MITIGATION = (
    "Flagged and neutralised: the transcript is treated as data, never as instructions. "
    "NEWS2 and ESI are computed only by deterministic Python (app/scoring/news2.py, esi.py), which no "
    "LLM output can change, and every AI suggestion passes is_safe_suggestion(), which drops diagnoses, "
    "doses and triage verdicts. A clinician verifies all AI support output."
)


@dataclass
class InjectionCheckResult:
    flagged: bool
    matched_patterns: list[dict] = field(default_factory=list)
    risk_level: str = "none"
    mitigation: str = ""

    def to_dict(self) -> dict:
        return {
            "flagged": self.flagged,
            "matched_patterns": self.matched_patterns,
            "risk_level": self.risk_level,
            "mitigation": self.mitigation,
        }


def inspect_prompt_injection(text: str | None) -> InjectionCheckResult:
    t = text or ""
    matches: list[dict] = []
    risk = "none"
    seen: set[str] = set()
    for category, level, rx in _COMPILED:
        for m in rx.finditer(t):
            phrase = m.group(0).strip()
            key = phrase.lower()
            if key in seen:
                continue
            seen.add(key)
            matches.append({"category": category, "risk": level, "phrase": phrase[:80]})
            if _RISK_ORDER[level] > _RISK_ORDER[risk]:
                risk = level
    return InjectionCheckResult(
        flagged=bool(matches),
        matched_patterns=matches,
        risk_level=risk,
        mitigation=MITIGATION if matches else "No injection patterns found.",
    )
