"""The complete local pipeline: recording -> transcript -> values -> checks -> draft report.

A draft stays on this computer. Only confirm_draft(), called with the paramedic's decisions, can
turn it into a case on the hospital board.
"""

from __future__ import annotations

import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlmodel import Session

from app.config import get_settings
from app.db import HandoverDraftRow, get_engine, log_audit, save_case
from app.schema import ATMIST, CasePayload, TimelineEntry, Vitals, utc_now_iso
from app.schemas.handover import FieldResult, FieldStatus
from app.services.asr_service import Transcription, get_asr_service
from app.services.llm_service import LLMResponseError, LLMUnavailableError, get_llm_service
from app.services.report_service import LABELS, HandoverReport, build_report
from app.utils.audio_utils import SUPPORTED_EXTENSIONS, InvalidAudioError
from app.utils.fact_check import RANGES, _clean_bp, check_extraction
from app.utils.second_listen import compare_listens
from app.utils.number_words import convert_numbers

NEEDS_DECISION = (FieldStatus.UNCERTAIN, FieldStatus.CONFLICTING)
LIST_FIELDS = ("symptoms", "medical_history", "allergies", "interventions")


class DraftNotFoundError(KeyError):
    pass


class ConfirmationError(ValueError):
    """The paramedic still has something to decide, or a decision is not usable."""

    def __init__(self, message: str, fields: Optional[list[str]] = None) -> None:
        super().__init__(message)
        self.fields = fields or []


class Timings(BaseModel):
    preprocess_ms: int = 0
    asr_ms: int = 0
    llm_ms: int = 0
    validation_ms: int = 0
    report_ms: int = 0
    total_ms: int = 0
    slowest: str = ""


class HandoverDraft(BaseModel):
    id: str
    status: str = "awaiting_confirmation"
    created_at: str
    updated_at: str
    transcript: Transcription  # .text is exactly what Whisper wrote
    fields: dict[str, FieldResult]
    needs_review: list[str]
    missing_fields: list[str]
    notes: list[str] = Field(default_factory=list)  # unclear statements quoted from the transcript
    warnings: list[str] = Field(default_factory=list)  # speech that may have been lost or misheard
    extraction_error: Optional[str] = None  # the language model failed; values come from the rules only
    report: HandoverReport
    timings: Timings
    models: dict[str, Optional[str]]
    llm_attempts: int = 0
    peak_memory_mb: int = 0  # this server only; Ollama uses its own memory
    confirmed_at: Optional[str] = None
    case_id: Optional[str] = None


def _peak_memory_mb() -> int:
    try:
        import resource
    except ImportError:  # Windows
        return 0
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak / (1024 * 1024 if sys.platform == "darwin" else 1024))


def flag_doubtful_speech(fields: dict[str, FieldResult], asr: Transcription) -> None:
    """A number Whisper itself was unsure of is never shown as certain."""
    doubtful: set[str] = set()
    for w in asr.uncertain_words:
        doubtful.update(re.findall(r"\d+", re.sub(r"(?i)spo\s*2", "", convert_numbers(w.text)[0])))
    for name, r in fields.items():
        if r.status is not FieldStatus.EXTRACTED or r.value is None or isinstance(r.value, list):
            continue
        if doubtful & set(re.findall(r"\d+", str(r.value))):
            r.status, r.reason = FieldStatus.UNCERTAIN, "Whisper was unsure of this number. Please confirm."


NUMBERS = ("patient.age", "eta_minutes", "vitals.blood_pressure", "vitals.pulse", "vitals.respiratory_rate", "vitals.spo2",
           "vitals.blood_glucose", "vitals.temperature", "vitals.gcs", "symptom_onset")


def flag_hindi_tamil_numbers(fields: dict[str, FieldResult], asr: Transcription) -> None:
    """One recording of GH_TEST_005 was heard as BP 104/56, 104/86 and 104/96 by different models. Until accuracy
    in these languages is proven, the paramedic confirms every number."""
    if asr.language in ("hi", "ta"):
        # GH_TEST_006: "painkiller" was written as "women", and a man was shown as female with no question asked
        for r in fields.values():
            if r.status is FieldStatus.EXTRACTED and not re.search(r"\d", convert_numbers(str(r.value))[0]):
                r.status, r.reason = FieldStatus.UNCERTAIN, f"{'Tamil' if asr.language == 'ta' else 'Hindi'} can be misheard. Please confirm."
        for name in NUMBERS:
            r = fields.get(name)
            if r and r.status is FieldStatus.EXTRACTED and re.search(r"\d", convert_numbers(str(r.value))[0]):
                r.status, r.reason = FieldStatus.UNCERTAIN, "Numbers in Hindi and Tamil can be misheard. Please confirm."


def flag_unreliable_transcript(fields: dict[str, FieldResult], asr: Transcription) -> None:
    """When part of the speech was lost or garbled, nothing taken from it is shown as certain."""
    if asr.warnings:
        for r in fields.values():
            if r.status is FieldStatus.EXTRACTED:
                r.status, r.reason = FieldStatus.UNCERTAIN, "The recording was not heard clearly. Please confirm."


def _store_recording(draft_id: str, data: bytes, extension: str) -> str:
    folder = Path(get_settings().media_dir).expanduser().resolve() / "handovers" / draft_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"original{extension}"
    path.write_bytes(data)
    return str(path)


def _save(draft: HandoverDraft, audio_path: Optional[str] = None) -> None:
    with Session(get_engine()) as session:
        row = session.get(HandoverDraftRow, draft.id) or HandoverDraftRow(
            id=draft.id, created_at=draft.created_at, updated_at=draft.updated_at, payload_json="", audio_path=audio_path)
        row.status, row.updated_at, row.case_id = draft.status, draft.updated_at, draft.case_id
        row.payload_json = draft.model_dump_json()
        session.add(row)
        session.commit()


def get_draft(draft_id: str) -> HandoverDraft:
    with Session(get_engine()) as session:
        row = session.get(HandoverDraftRow, draft_id)
        if not row:
            raise DraftNotFoundError(draft_id)
        return HandoverDraft.model_validate_json(row.payload_json)


def get_recording(draft_id: str) -> Path:
    with Session(get_engine()) as session:
        row = session.get(HandoverDraftRow, draft_id)
    root = Path(get_settings().media_dir).expanduser().resolve()
    path = Path(row.audio_path).resolve() if row and row.audio_path else None
    if not path or root not in path.parents or not path.is_file():
        raise DraftNotFoundError(draft_id)
    return path


def process_recording(data: bytes, file_name: str, language: Optional[str] = None) -> HandoverDraft:
    """Runs the whole pipeline and saves a draft. Nothing is sent anywhere."""
    started = time.perf_counter()
    extension = Path(file_name).suffix.lower() or ".wav"
    if extension not in SUPPORTED_EXTENSIONS:
        raise InvalidAudioError(f"Unsupported audio format: {extension}")
    asr = get_asr_service().transcribe(data, language=language, file_name=Path(file_name).name, extension=extension)
    draft_id = f"HD-{uuid.uuid4().hex[:10].upper()}"
    audio_path = _store_recording(draft_id, data, extension)

    t = Timings(preprocess_ms=asr.preprocess_ms, asr_ms=asr.asr_ms + asr.second_listen_ms)
    error = raw = None
    attempts, model = 0, get_settings().local_llm_model
    try:
        result = get_llm_service().extract(asr.text, english=asr.english_text)
        data_out, fields, raw, attempts = result.data, result.fields, result.raw_output, result.attempts
        t.llm_ms, t.validation_ms = result.llm_ms, result.validation_ms
    except (LLMUnavailableError, LLMResponseError, ValueError) as exc:
        # The transcript and whatever the rules can find are still worth showing
        error = str(exc)
        data_out, fields = compare_listens({}, asr.text, asr.english_text) if asr.english_text else check_extraction({}, asr.text)
    flag_doubtful_speech(fields, asr)
    flag_unreliable_transcript(fields, asr)
    flag_hindi_tamil_numbers(fields, asr)

    at = time.perf_counter()
    report = build_report(fields, confirmed=False, warnings=asr.warnings)
    t.report_ms = int((time.perf_counter() - at) * 1000)
    t.total_ms = int((time.perf_counter() - started) * 1000)
    parts = {"preprocess": t.preprocess_ms, "speech recognition": t.asr_ms, "language model": t.llm_ms,
             "validation": t.validation_ms, "report": t.report_ms}
    t.slowest = max(parts, key=parts.get)

    now = utc_now_iso()
    draft = HandoverDraft(
        id=draft_id, created_at=now, updated_at=now, transcript=asr, fields=fields,
        needs_review=[n for n, r in fields.items() if r.status in NEEDS_DECISION],
        missing_fields=data_out.missing_fields, warnings=asr.warnings, extraction_error=error,
        notes=[u for u in data_out.uncertainties if not any(u.startswith(f"{n}: ") for n in fields)],
        report=report, timings=t, models={"speech": f"whisper {asr.model}", "language": None if error else model},
        llm_attempts=attempts, peak_memory_mb=_peak_memory_mb(),
    )
    _save(draft, audio_path)
    log_audit(case_id=draft.id, event_type="draft.created", created_at=now, transcript=asr.text, raw_llm_output=raw,
              validated_obj={n: r.model_dump(mode="json") for n, r in fields.items()},
              provider=f"whisper:{asr.model} | {'rules only' if error else 'ollama:' + model}")
    return draft


def _decided(field: str, value: Any) -> Any:
    """The paramedic's value in the right type. None = "unknown" is a valid decision."""
    if value is None or value == "" or value == []:
        return None
    if field in LIST_FIELDS:
        return [str(v).strip() for v in (value if isinstance(value, list) else [value]) if str(v).strip()] or None
    if field == "vitals.blood_pressure":
        bp = _clean_bp(value)
        if not bp:
            raise ConfirmationError("Blood pressure must look like 120/80.", [field])
        return bp
    key = field.split(".")[-1]
    if key in RANGES:
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ConfirmationError(f"{LABELS[field]} must be a number.", [field]) from None
        lo, hi = RANGES[key]
        if not lo <= number <= hi:
            raise ConfirmationError(f"{LABELS[field]} must be between {lo} and {hi}.", [field])
        return number if key == "temperature" else int(number)
    if field == "patient.sex":
        if str(value).lower() not in ("male", "female", "other"):
            raise ConfirmationError("Sex must be male, female or other.", [field])
        return str(value).lower()
    return str(value).strip()


def confirm_draft(draft_id: str, decisions: dict[str, Any], warnings_checked: bool = False) -> HandoverDraft:
    """Apply the paramedic's decisions. Every uncertain or conflicting field needs one."""
    draft = get_draft(draft_id)
    if draft.status == "confirmed":
        raise ConfirmationError("This handover is already confirmed.")
    unknown = [f for f in decisions if f not in LABELS]
    if unknown:
        raise ConfirmationError(f"Unknown field: {', '.join(unknown)}", unknown)
    open_fields = [f for f in draft.needs_review if f not in decisions]
    if open_fields:
        raise ConfirmationError("Please decide: " + ", ".join(LABELS[f] for f in open_fields) + ".", open_fields)
    if draft.warnings and not warnings_checked:
        raise ConfirmationError("Part of the recording may be missing. Please check it first. " + " ".join(draft.warnings))

    before = {n: draft.fields[n].model_dump(mode="json") for n in decisions if n in draft.fields}
    for name, value in decisions.items():
        old = draft.fields.get(name, FieldResult())
        new = _decided(name, value)
        history = [v for v in (old.value, *old.corrected_from) if v not in (None, [], new)]
        draft.fields[name] = FieldResult(value=new, status=FieldStatus.CONFIRMED, corrected_from=history)
    for r in draft.fields.values():  # the rest was shown on the same screen and accepted as it stood
        if r.status is FieldStatus.EXTRACTED:
            r.status = FieldStatus.CONFIRMED

    now = utc_now_iso()
    draft.status, draft.confirmed_at, draft.updated_at = "confirmed", now, now
    draft.needs_review = []
    draft.missing_fields = [f for f in draft.missing_fields if draft.fields[f].status is FieldStatus.MISSING]
    draft.report = build_report(draft.fields, confirmed=True)
    _save(draft)
    log_audit(case_id=draft.id, event_type="draft.confirmed", created_at=now,
              validated_obj={"decisions": decisions, "before": before}, provider="paramedic")
    return draft


_AVPU = ((r"unresponsive|unconscious|not responding", "U"), (r"pain", "P"), (r"voice|verbal|drows", "V"),
         (r"confus|disorient", "C"), (r"alert|conscious|awake|talking", "A"))


def _to_atmist(draft: HandoverDraft) -> ATMIST:
    """The app's existing case format, so the hospital board, scores and alerts work unchanged."""
    v = {n: r.value for n, r in draft.fields.items()}
    bp = v.get("vitals.blood_pressure")
    temp = v.get("vitals.temperature")
    level = str(v.get("vitals.consciousness") or "").lower()
    started = re.search(r"(\d{1,3})\s*-?\s*(h|min|मिन|घंट|நிமி|மணி|nimi)", convert_numbers(str(v.get("symptom_onset") or ""))[0], re.I)
    given = v.get("interventions") or []
    # The old format has no history field: keep it visible instead of dropping it
    findings = list(v.get("symptoms") or []) + [f"history: {h}" for h in v.get("medical_history") or [] if h != "none"]
    if started is None and v.get("symptom_onset"):
        findings.append(f"started: {v['symptom_onset']}")
    return ATMIST(
        age=v.get("patient.age"), sex={"male": "M", "female": "F", "other": "O"}.get(v.get("patient.sex")),
        time_of_onset_min=int(started.group(1)) * (60 if started.group(2).lower() in ("h", "घंट", "மணி") else 1) if started else None,
        mechanism_or_complaint=v.get("chief_complaint"), injuries_findings=findings,
        vitals=Vitals(
            sbp=int(bp.split("/")[0]) if bp else None, dbp=int(bp.split("/")[1]) if bp else None,
            hr=v.get("vitals.pulse"), rr=v.get("vitals.respiratory_rate"), spo2=v.get("vitals.spo2"),
            glucose_mgdl=v.get("vitals.blood_glucose"), gcs=v.get("vitals.gcs"), on_oxygen=True if any(re.search(r"oxygen|\bo2\b", x, re.I) for x in given) else None,
            temp_c=round((temp - 32) * 5 / 9, 1) if temp and temp > 45 else temp,
            avpu=next((code for p, code in _AVPU if re.search(p, level)), None),
        ),
        treatments=given, allergies=v.get("allergies") or None, eta_min=v.get("eta_minutes"),
        language_detected={"hi": "hi-en", "ta": "ta-en"}.get(draft.transcript.language, "en"),
    )


def create_hospital_case(draft_id: str) -> CasePayload:
    """Builds the hospital case from a confirmed draft. Refuses anything unconfirmed."""
    from app.pipeline import _score_case

    draft = get_draft(draft_id)
    if draft.status != "confirmed":
        raise ConfirmationError("The paramedic must confirm this handover before it is sent.")
    if draft.case_id:
        raise ConfirmationError("This handover was already sent to the hospital.")
    atmist, now = _to_atmist(draft), utc_now_iso()
    scoring = _score_case(atmist)
    case = CasePayload(
        id=f"GH-{uuid.uuid4().hex[:6].upper()}", created_at=now, updated_at=now, atmist=atmist, scoring=scoring,
        transcript=draft.transcript.text, asr_provider=f"local-whisper:{draft.transcript.model}",
        llm_provider=f"ollama:{draft.models['language']}" if draft.models["language"] else "local-rules",
        latency_ms=draft.timings.total_ms, vitals_confirmed=True, vitals_confirmed_by="tap",
        timeline=[TimelineEntry(timestamp=now, source="initial", transcript=draft.transcript.text, changed_fields={"initial": True},
                                vitals_snapshot=atmist.vitals.model_copy(deep=True), treatments_added=list(atmist.treatments),
                                news2_total=scoring.news2.total_score, esi_level=scoring.esi.level)],
    )
    save_case(case)
    draft.case_id, draft.updated_at = case.id, now
    _save(draft)
    log_audit(case_id=case.id, event_type="handover.sent_after_confirmation", created_at=now, transcript=case.transcript,
              validated_obj=atmist.model_dump(), provider=f"draft {draft.id}")
    return case
