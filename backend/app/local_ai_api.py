"""The local AI endpoints: each service on its own, and the complete handover pipeline.

They need an EMT sign-in like the rest of /api (app/main.py); only /api/health is open.
Order for a handover: process -> (paramedic reviews) -> confirm -> send. Only "send" reaches the
hospital board, and it refuses a handover that has not been confirmed.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import get_settings
from app.schema import CasePayload
from app.schemas.handover import ExtractionResult
from app.services import handover_service as handover
from app.services.asr_service import ModelUnavailableError, Transcription, TranscriptionError, get_asr_service
from app.services.llm_service import CloudModelError, LLMResponseError, LLMUnavailableError, get_llm_service
from app.services.tts_service import TTSError, UnsupportedLanguageError, get_tts_service
from app.utils.audio_utils import AudioError

router = APIRouter(prefix="/api", tags=["local AI"])
Language = Literal["en", "hi", "ta"]


class ExtractRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=8000)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    language: Language = "en"


class ConfirmRequest(BaseModel):
    # field -> the paramedic's value; null means "unknown". Every field in needs_review must be here.
    decisions: dict[str, Any] = Field(default_factory=dict)
    warnings_checked: bool = False


def _read_upload(audio: UploadFile) -> tuple[bytes, str]:
    limit_mb = get_settings().max_audio_mb
    data = audio.file.read(int(limit_mb * 1024 * 1024) + 1)
    if len(data) > limit_mb * 1024 * 1024:
        raise HTTPException(413, f"The recording is larger than {limit_mb:g} MB.")
    return data, Path(audio.filename or "recording.wav").name


@contextmanager
def _speech_errors() -> Iterator[None]:
    try:
        yield
    except AudioError as exc:
        raise HTTPException(422, str(exc)) from exc
    except ModelUnavailableError as exc:
        raise HTTPException(503, str(exc)) from exc
    except TranscriptionError as exc:
        raise HTTPException(500, str(exc)) from exc


# Plain "def": FastAPI runs these in worker threads, so a slow model does not freeze the live app
@router.post("/asr/transcribe", response_model=Transcription)
def transcribe(audio: UploadFile = File(...), language: Optional[Language] = Form(default=None)) -> Transcription:
    data, name = _read_upload(audio)
    with _speech_errors():
        return get_asr_service().transcribe(data, language=language, file_name=name,
                                            extension=Path(name).suffix.lower() or ".wav")


@router.post("/llm/extract", response_model=ExtractionResult)
def extract(body: ExtractRequest) -> ExtractionResult:
    try:
        return get_llm_service().extract(body.transcript)
    except (LLMUnavailableError, CloudModelError) as exc:
        raise HTTPException(503, str(exc)) from exc
    except LLMResponseError as exc:
        raise HTTPException(502, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/tts/generate", response_class=FileResponse)
def generate_speech(body: SpeechRequest) -> FileResponse:
    try:
        r = get_tts_service().generate(body.text, body.language)
    except (UnsupportedLanguageError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except TTSError as exc:
        raise HTTPException(503, str(exc)) from exc
    return FileResponse(r.audio_path, media_type="audio/wav", filename="speech.wav", headers={
        "X-Voice": r.voice, "X-TTS-Ms": str(r.tts_ms), "X-Audio-Seconds": str(r.audio_duration_sec)})


@router.post("/handover/process", response_model=handover.HandoverDraft)
def process_handover(audio: UploadFile = File(...), language: Optional[Language] = Form(default=None)) -> handover.HandoverDraft:
    """Recording -> draft ATMIST report for the paramedic to review. Nothing is sent to a hospital."""
    data, name = _read_upload(audio)
    with _speech_errors():
        return handover.process_recording(data, name, language)


@router.get("/drafts/{draft_id}", response_model=handover.HandoverDraft)
def read_draft(draft_id: str) -> handover.HandoverDraft:
    try:
        return handover.get_draft(draft_id)
    except handover.DraftNotFoundError as exc:
        raise HTTPException(404, "Draft not found") from exc


@router.get("/drafts/{draft_id}/audio", response_class=FileResponse)
def read_recording(draft_id: str) -> FileResponse:
    try:
        return FileResponse(handover.get_recording(draft_id))
    except handover.DraftNotFoundError as exc:
        raise HTTPException(404, "Recording not found") from exc


@router.post("/drafts/{draft_id}/confirm", response_model=handover.HandoverDraft)
def confirm(draft_id: str, body: ConfirmRequest) -> handover.HandoverDraft:
    """The paramedic's decisions. Still not sent to the hospital."""
    try:
        return handover.confirm_draft(draft_id, body.decisions, body.warnings_checked)
    except handover.DraftNotFoundError as exc:
        raise HTTPException(404, "Draft not found") from exc
    except handover.ConfirmationError as exc:
        raise HTTPException(409, {"message": str(exc), "fields": exc.fields}) from exc


@router.post("/drafts/{draft_id}/send", response_model=CasePayload)
async def send_to_hospital(draft_id: str) -> CasePayload:
    """Puts a confirmed handover on the hospital board."""
    from app.main import hub

    try:
        case = await run_in_threadpool(handover.create_hospital_case, draft_id)
    except handover.DraftNotFoundError as exc:
        raise HTTPException(404, "Draft not found") from exc
    except handover.ConfirmationError as exc:
        raise HTTPException(409, {"message": str(exc), "fields": exc.fields}) from exc
    await hub.broadcast_er("case.created", case.model_dump())
    return case


@router.get("/health")
def local_ai_health() -> dict[str, Any]:
    started = time.perf_counter()
    asr = get_asr_service()
    try:
        from app.asr import _import_faster_whisper

        _import_faster_whisper()
        speech = {"available": True, "model": asr.model_name, "loaded": asr.loaded, "detail": "ready"}
    except Exception:
        speech = {"available": False, "model": asr.model_name, "loaded": False, "detail": "Faster-Whisper is not installed."}
    try:
        llm = get_llm_service().status()
    except CloudModelError as exc:
        llm = {"available": False, "model": get_settings().local_llm_model, "detail": str(exc)}
    voices = get_tts_service().status()
    return {
        "status": "ok" if speech["available"] and llm["available"] else "degraded",  # speech output is optional
        "backend": True, "asr": speech, "llm": llm, "tts": voices,
        "check_ms": int((time.perf_counter() - started) * 1000),
    }
