"""What the local extraction returns: the values, and how far each one can be trusted."""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class FieldStatus(str, Enum):
    EXTRACTED = "extracted"
    MISSING = "missing"
    UNCERTAIN = "uncertain"
    CONFLICTING = "conflicting"
    CONFIRMED = "paramedic_confirmed"  # set only by a person, never by this code


class FieldResult(BaseModel):
    """One field. `value` is empty when the paramedic has to choose; every candidate is kept."""

    value: Any = None
    status: FieldStatus = FieldStatus.MISSING
    corrected_from: list[Any] = Field(default_factory=list)  # values the speaker took back
    alternatives: list[Any] = Field(default_factory=list)  # candidates still to be decided
    alternatives_heard: bool = True  # False: the model guessed these, nobody was heard saying them
    reason: Optional[str] = None


class Patient(BaseModel):
    age: Optional[int] = None
    sex: Optional[str] = None


class SymptomOnset(BaseModel):
    as_stated: Optional[str] = None
    minutes_ago: Optional[int] = None
    approximate: Optional[bool] = None


class VitalSigns(BaseModel):
    blood_pressure: Optional[str] = None
    pulse: Optional[int] = None
    respiratory_rate: Optional[int] = None
    spo2: Optional[int] = None
    blood_glucose: Optional[int] = None
    temperature: Optional[float] = None
    consciousness: Optional[str] = None
    gcs: Optional[int] = None  # found by the rules, not asked of the model


class HandoverData(BaseModel):
    patient: Patient = Field(default_factory=Patient)
    chief_complaint: Optional[str] = None
    symptom_onset: SymptomOnset = Field(default_factory=SymptomOnset)
    symptoms: list[str] = Field(default_factory=list)
    medical_history: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)  # empty = not mentioned; ["none"] = said to have none
    vitals: VitalSigns = Field(default_factory=VitalSigns)
    interventions: list[str] = Field(default_factory=list)
    eta_minutes: Optional[int] = None
    uncertainties: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    transcript: str  # unchanged input
    data: HandoverData
    fields: dict[str, FieldResult]
    needs_review: list[str]  # fields that are uncertain or conflicting
    raw_output: str  # exactly what the model wrote
    model: str
    attempts: int
    llm_ms: int
    validation_ms: int = 0
    model_load_ms: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0


# What the model must fill in. Corrections and conflicts are listed, never decided, by the model.
MODEL_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "age": {"type": ["integer", "null"]},
        "sex": {"type": ["string", "null"], "enum": ["male", "female", None]},
        "chief_complaint": {"type": ["string", "null"]},
        "symptom_onset": {"type": ["string", "null"]},
        "symptoms": {"type": "array", "items": {"type": "string"}},
        "medical_history": {"type": "array", "items": {"type": "string"}},
        "allergies": {"type": "array", "items": {"type": "string"}},
        "blood_pressure": {"type": ["string", "null"]},
        "pulse": {"type": ["integer", "null"]},
        "respiratory_rate": {"type": ["integer", "null"]},
        "spo2": {"type": ["integer", "null"]},
        "blood_glucose": {"type": ["integer", "null"]},
        "temperature": {"type": ["number", "null"]},
        "consciousness": {"type": ["string", "null"]},
        "interventions": {"type": "array", "items": {"type": "string"}},
        "eta_minutes": {"type": ["integer", "null"]},
        "unclear_statements": {"type": "array", "items": {"type": "string"}},
    },
}
MODEL_OUTPUT_SCHEMA["required"] = list(MODEL_OUTPUT_SCHEMA["properties"])
