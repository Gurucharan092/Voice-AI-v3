"""Builds the ATMIST handover report from checked values. Plain rules: no AI writes any of it."""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.handover import FieldResult, FieldStatus

# (section letter, section title, [(field, label, unit)])
SECTIONS: tuple[tuple[str, str, tuple[tuple[str, str, str], ...]], ...] = (
    ("A", "Age", (("patient.age", "Age", "years"), ("patient.sex", "Sex", ""))),
    ("T", "Time", (("symptom_onset", "Started", ""), ("eta_minutes", "Arriving in", "minutes"))),
    ("M", "Mechanism or complaint", (("chief_complaint", "Main problem", ""),)),
    ("I", "Injuries and relevant information", (("symptoms", "Symptoms", ""), ("medical_history", "History", ""), ("allergies", "Allergies", ""))),
    ("S", "Signs", (("vitals.blood_pressure", "Blood pressure", "mmHg"), ("vitals.pulse", "Pulse", "per minute"),
                    ("vitals.respiratory_rate", "Breathing rate", "per minute"), ("vitals.spo2", "SpO2", "%"),
                    ("vitals.blood_glucose", "Blood glucose", "mg/dL"), ("vitals.temperature", "Temperature", "degrees"), ("vitals.gcs", "GCS", ""),
                    ("vitals.consciousness", "Consciousness", ""))),
    ("T", "Treatment", (("interventions", "Given", ""),)),
)
LABELS = {field: label for _, _, rows in SECTIONS for field, label, _ in rows}
# Left out of the report when not stated, because they often do not apply
OPTIONAL = {"symptoms", "medical_history", "vitals.temperature", "vitals.gcs"}


class ReportLine(BaseModel):
    field: str
    label: str
    text: str
    status: FieldStatus


class ReportSection(BaseModel):
    letter: str
    title: str
    lines: list[ReportLine] = Field(default_factory=list)


class HandoverReport(BaseModel):
    confirmed: bool
    sections: list[ReportSection]
    text: str


def _value(value: Any, unit: str) -> str:
    if value == ["none"]:
        return "none known"
    shown = ", ".join(map(str, value)) if isinstance(value, list) else str(value)
    return f"{shown}{'' if unit == '%' else ' '}{unit}".strip()


def _line(field: str, label: str, unit: str, r: FieldResult) -> Optional[ReportLine]:
    if r.status is FieldStatus.MISSING:
        return None if field in OPTIONAL else ReportLine(field=field, label=label, text="not stated", status=r.status)
    text = _value(r.value, unit) if r.value not in (None, []) else ""
    if r.status is FieldStatus.CONFIRMED:
        text = text or "unknown"
    elif r.status is FieldStatus.CONFLICTING:
        text = f"CONFLICT: {' or '.join(_value(a, unit) for a in r.alternatives)}"
    elif r.status is FieldStatus.UNCERTAIN:
        options = " or ".join(_value(a, unit) for a in r.alternatives)
        text = "; ".join(x for x in (text, f"{'possibly' if r.alternatives_heard else 'not heard, AI guess:'} {options}" if options else "") if x) + " [PLEASE CONFIRM]"
    if r.corrected_from:
        text += f" (corrected from {', '.join(_value(a, unit) for a in r.corrected_from)})"
    return ReportLine(field=field, label=label, text=text.strip(), status=r.status)


def build_report(fields: dict[str, FieldResult], confirmed: bool, warnings: Optional[list[str]] = None) -> HandoverReport:
    sections = []
    for letter, title, rows in SECTIONS:
        lines = [x for x in (_line(f, label, unit, fields.get(f, FieldResult())) for f, label, unit in rows) if x]
        sections.append(ReportSection(letter=letter, title=title, lines=lines))
    head = "AMBULANCE HANDOVER (ATMIST), " + ("CONFIRMED BY PARAMEDIC" if confirmed else "DRAFT, NOT CONFIRMED")
    out = [head]
    for s in sections:
        out.append(f"\n{s.letter}: {s.title}")
        out += [f"  {x.label}: {x.text}" for x in s.lines] or ["  not stated"]
    if warnings and not confirmed:
        out += ["\nCheck the recording"] + [f"  {w}" for w in warnings]
    return HandoverReport(confirmed=confirmed, sections=sections, text="\n".join(out))
