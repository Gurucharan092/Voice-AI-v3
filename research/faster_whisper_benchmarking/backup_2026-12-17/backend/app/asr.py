"""Speech-to-text service: Groq Whisper -> Gemini Audio -> local faster-whisper -> browser transcript hint."""
# Local faster-whisper runs only when ENABLE_LOCAL_ASR_FALLBACK=true and the package is installed
# (docker-compose.local-ai.yml builds the backend image with it and the "small" model baked in).

import asyncio
import base64
import os
import tempfile
import threading
from dataclasses import dataclass
from typing import Optional
import httpx

from app import ai_status, usage
from app.config import get_settings

CLINICAL_ASR_PROMPT = (
    "48-year-old male, chest pain 30 minutes-aa irukku, heavy sweating, "
    "BP 90 by 60, pulse 118, SpO2 94, RR 28, SpO2 88, glucose 250, "
    "aspirin kuduthutom, nebulizer, IV saline, oxygen, 7 minutes-la vandhuduvom. "
    "55 male, moochu vida kashtam, wheezing, saans lene mein takleef, "
    "seene mein dard, AVPU alert, unresponsive, GCS 15, ETA 5 minutes."
)


# Extra code-switched vocabulary for the local Whisper "small" model, which mishears more
# Tamil/Hindi-English words than Groq's large model ("fits vandhuduchu" -> "fixed one-litch").
# Cloud Whisper keeps CLINICAL_ASR_PROMPT unchanged (it scored 100% on test-audio/).
LOCAL_ASR_PROMPT = CLINICAL_ASR_PROMPT + (
    " 62 female, fits vandhuchu 10 minutes munnadi, 2 minutes-ku mela, seizure, "
    "drowsy-aa irukkanga, mayakkam, vomiting, temperature 101, oxygen 2 liters pottutom, "
    "sugar low, 20 minute pehle, behosh."
)


@dataclass
class ASRResult:
    transcript: str
    provider: str
    language: Optional[str] = None


class ASRError(RuntimeError):
    """Raised when all configured ASR providers fail."""


def _describe(exc: Exception) -> str:
    """Timeouts stringify to '' and were reported as blank errors; always include the type."""
    text = str(exc).strip()
    return f"{type(exc).__name__}: {text}" if text else type(exc).__name__


def _infer_extension(filename: Optional[str], content_type: Optional[str]) -> str:
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()
        if ext in {".webm", ".mp4", ".m4a", ".wav", ".ogg", ".mp3"}:
            return ext
    ct = (content_type or "").lower()
    if "mp4" in ct or "m4a" in ct or "aac" in ct:
        return ".mp4"
    if "wav" in ct:
        return ".wav"
    if "ogg" in ct:
        return ".ogg"
    return ".webm"


async def _call_groq_whisper(
    audio_bytes: bytes,
    filename: str,
    content_type: str,
) -> ASRResult:
    settings = get_settings()
    if not settings.groq_api_key or settings.groq_api_key.startswith("gsk_your_"):
        raise ASRError("GROQ_API_KEY is not configured")

    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
    files = {"file": (filename, audio_bytes, content_type)}
    data = {
        "model": settings.groq_asr_model,
        "prompt": CLINICAL_ASR_PROMPT,
        "response_format": "verbose_json",
    }

    async with httpx.AsyncClient(timeout=settings.asr_timeout_sec) as client:
        resp = await client.post(url, headers=headers, files=files, data=data)
        usage.record("groq_asr", resp.headers, status=resp.status_code)
        if resp.status_code >= 400:
            raise ASRError(f"Groq Whisper HTTP {resp.status_code}: {resp.text[:200]}")
        payload = resp.json()

    text = (payload.get("text") or "").strip()
    if not text:
        raise ASRError("Groq Whisper returned an empty transcript")
    return ASRResult(
        transcript=text,
        provider="groq-whisper",
        language=payload.get("language"),
    )


async def _call_gemini_audio(audio_bytes: bytes, content_type: str) -> ASRResult:
    settings = get_settings()
    if not settings.gemini_api_key or settings.gemini_api_key.startswith("AIza_your_"):
        raise ASRError("GEMINI_API_KEY is not configured")

    mime = content_type.split(";")[0].strip() or "audio/webm"
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_llm_model}:generateContent"
    )
    headers = {"x-goog-api-key": settings.gemini_api_key}
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Transcribe this emergency ambulance handover speech verbatim. "
                            "It may mix Tamil, Hindi, and English. Output ONLY the transcript text."
                        )
                    },
                    {"inlineData": {"mimeType": mime, "data": b64}},
                ],
            }
        ]
    }

    async with httpx.AsyncClient(timeout=settings.asr_timeout_sec) as client:
        resp = await client.post(url, headers=headers, json=body)
        usage.record("gemini_asr", resp.headers, status=resp.status_code)
        if resp.status_code >= 400:
            raise ASRError(f"Gemini Audio HTTP {resp.status_code}: {resp.text[:200]}")
        payload = resp.json()

    text = (payload["candidates"][0]["content"]["parts"][0]["text"] or "").strip()
    if not text:
        raise ASRError("Gemini Audio returned an empty transcript")
    return ASRResult(transcript=text, provider="gemini-audio", language="auto")


_local_model = None
# One transcription at a time: the model is CPU-bound, and loading it twice would double memory.
_local_lock = threading.Lock()
# "off" | "not_installed" | "loading" | "ready" | "failed"; shown on the EMT screen via /health
_local_state: dict[str, Optional[str]] = {"state": None, "detail": None}


def _get_local_whisper_model(model_name: str):
    global _local_model
    with _local_lock:
        if _local_model is None:
            WhisperModel = _import_faster_whisper().WhisperModel

            _local_state.update(state="loading", detail=f"loading Whisper '{model_name}' (first run downloads it)")
            try:
                _local_model = WhisperModel(
                    model_name, device="cpu", compute_type="int8", cpu_threads=local_whisper_threads()
                )
            except Exception as exc:
                _local_state.update(state="failed", detail=f"{type(exc).__name__}: {exc}"[:200])
                raise
            _local_state.update(state="ready", detail=f"Whisper '{model_name}' on this computer's CPU")
    return _local_model


def local_whisper_threads() -> int:
    configured = get_settings().local_whisper_cpu_threads
    if configured > 0:
        return configured
    # faster-whisper's default is 4 threads; the physical cores (about half the logical ones) are faster
    return max(4, (os.cpu_count() or 4) // 2)


def local_whisper_beam_size() -> int:
    s = get_settings()
    if s.local_whisper_beam_size > 0:
        return s.local_whisper_beam_size
    # large-v3-turbo on a CPU: greedy decoding is about twice as fast, at a small cost in accuracy
    return 1 if "large" in s.local_whisper_model.lower() else 5


def local_asr_status() -> dict[str, Optional[str]]:
    """For /health: is the server's own Whisper usable right now, and if not, why."""
    if not get_settings().enable_local_asr_fallback:
        return {"state": "off", "detail": "ENABLE_LOCAL_ASR_FALLBACK is false"}
    if not local_asr_available():
        return {"state": "not_installed", "detail": "pip install -r requirements-local.txt"}
    if _local_state["state"] is None:
        return {"state": "loading", "detail": "model not loaded yet"}
    return dict(_local_state)


WHISPER_SAMPLE_RATE = 16000


def _resample_16k(samples, rate: int):
    import numpy as np

    if rate == WHISPER_SAMPLE_RATE or len(samples) == 0:
        return samples.astype(np.float32)
    n_out = int(round(len(samples) * WHISPER_SAMPLE_RATE / rate))
    x_old = np.linspace(0.0, 1.0, num=len(samples), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def _decode_wav(path: str):
    """WAV with Python's own wave module: no DLLs at all (the phone sends this when PyAV is blocked)."""
    import wave

    import numpy as np

    with wave.open(path, "rb") as wf:
        channels, width, rate, n = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes()
        raw = wf.readframes(n)
    if width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ASRError(f"Unsupported WAV sample width: {width * 8} bit")
    if channels > 1:
        data = data[: len(data) // channels * channels].reshape(-1, channels).mean(axis=1)
    return _resample_16k(data, rate)


def _decode_with_ffmpeg(path: str):
    import shutil
    import subprocess

    import numpy as np

    exe = shutil.which("ffmpeg")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "-nostdin", "-loglevel", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
            capture_output=True,
            timeout=60,
            check=True,
        ).stdout
    except Exception:
        return None
    return np.frombuffer(out, dtype="<i2").astype(np.float32) / 32768.0


def _decode_audio_16k(path: str):
    """Any phone recording (webm/opus, mp4/aac, ogg, wav, mp3) -> 16 kHz mono float32 for Whisper.

    WAV is read with Python's own wave module. Everything else needs PyAV (or an ffmpeg on PATH).
    faster-whisper's own loader passes an option PyAV 15+ removed, so PyAV is used directly here.
    """
    import numpy as np

    with open(path, "rb") as fh:
        head = fh.read(12)
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return _decode_wav(path)
    if not _pyav_usable():
        audio = _decode_with_ffmpeg(path)
        if audio is not None and len(audio):
            return audio
        raise ASRError(
            "NEEDS_WAV: this computer cannot decode compressed audio (PyAV is blocked or missing); "
            "the phone should send WAV"
        )
    import av  # type: ignore

    chunks = []
    resampler = av.AudioResampler(format="s16", layout="mono", rate=WHISPER_SAMPLE_RATE)
    with av.open(path, mode="r") as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ASRError("The recording has no audio track")
        for frame in container.decode(stream):
            frame.pts = None
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):  # flush
            chunks.append(out.to_ndarray().reshape(-1))
    if not chunks:
        raise ASRError("The recording is empty")
    return np.concatenate(chunks).astype(np.float32) / 32768.0


_av_usable: Optional[bool] = None


def _pyav_usable() -> bool:
    """PyAV decodes webm/mp4 recordings. Windows Smart App Control can block its unsigned FFmpeg
    DLLs ("An Application Control policy has blocked this file"); the app then works without it."""
    global _av_usable
    if _av_usable is None:
        try:
            import av  # type: ignore  # noqa: F401

            _av_usable = not getattr(av, "_goldenhour_stub", False)
        except Exception:  # ImportError, or OSError from a blocked DLL
            _av_usable = False
    return _av_usable


def _import_faster_whisper():
    """faster-whisper imports PyAV at load time but never uses it here (audio is decoded by
    _decode_audio_16k), so a blocked PyAV is replaced by an empty stand-in."""
    import sys
    import types

    if not _pyav_usable() and not getattr(sys.modules.get("av"), "_goldenhour_stub", False):
        stub = types.ModuleType("av")
        stub._goldenhour_stub = True  # type: ignore[attr-defined]
        sys.modules["av"] = stub
    import faster_whisper  # type: ignore

    return faster_whisper


def local_asr_available() -> bool:
    """True when local ASR is switched on and faster-whisper (with its engine) can be loaded."""
    if not get_settings().enable_local_asr_fallback:
        return False
    try:
        _import_faster_whisper()
    except Exception:
        return False
    return True


def local_asr_wav_only() -> bool:
    """No PyAV and no ffmpeg: local Whisper can only read WAV, so the phone converts recordings."""
    import shutil

    return local_asr_available() and not _pyav_usable() and shutil.which("ffmpeg") is None


def _call_local_faster_whisper(audio_bytes: bytes, ext: str) -> ASRResult:
    settings = get_settings()
    try:
        model = _get_local_whisper_model(settings.local_whisper_model)
    except ImportError as exc:
        raise ASRError("faster-whisper is not installed for local ASR fallback") from exc

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        try:
            audio = _decode_audio_16k(tmp_path)
        except ASRError:
            raise
        except Exception as exc:
            raise ASRError(f"Could not decode the recording: {type(exc).__name__}: {exc}") from exc
        if len(audio) < WHISPER_SAMPLE_RATE // 4:
            raise ASRError("The recording is too short to transcribe")
        with _local_lock:
            segments, info = model.transcribe(
                audio,
                initial_prompt=LOCAL_ASR_PROMPT,
                vad_filter=True,
                beam_size=local_whisper_beam_size(),
                # Short clips: carrying text between windows only spreads a mishearing
                condition_on_previous_text=False,
            )
            # segments is lazy: decoding happens while iterating, so keep it inside the lock
            transcript = " ".join(seg.text.strip() for seg in segments).strip()
        if not transcript:
            raise ASRError("Local faster-whisper returned an empty transcript")
        return ASRResult(
            transcript=transcript,
            provider="local-faster-whisper",
            language=getattr(info, "language", None),
        )
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


# Sent instead of audio when the phone did the speech recognition (see transcribe_audio)
NO_AUDIO_MARKER = b"GH-NO-AUDIO"


async def transcribe_audio(
    audio_bytes: bytes,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    transcript_hint: Optional[str] = None,
    cloud_only: bool = False,
) -> ASRResult:
    """Transcribe ambulance audio via Groq Whisper, Gemini Audio, local faster-whisper, or browser hint.

    cloud_only: raise CloudAIFailedError when both cloud providers fail, so the local pipeline can take over.
    """
    settings = get_settings()
    ext = _infer_extension(filename, content_type)
    safe_name = f"handover{ext}"
    safe_ct = content_type or ("audio/mp4" if ext == ".mp4" else "audio/webm")

    errors: list[str] = []
    cleaned_hint = (transcript_hint or "").strip()

    # The phone recognised the speech itself and sent no audio (Android cannot record and run
    # speech recognition on the same microphone): use its transcript as is.
    if audio_bytes.startswith(NO_AUDIO_MARKER) and cleaned_hint:
        return ASRResult(transcript=cleaned_hint, provider="phone-speech-recognition", language="auto")

    # With the phone's transcript in hand, do not wait for providers already known to be down
    # (each one would cost a full timeout); they are retried once their failure goes stale.
    # Same when this computer's own Whisper can take over.
    has_fallback = cloud_only or bool(cleaned_hint) or local_asr_available()
    skip = {p for p in ("groq", "gemini") if has_fallback and ai_status.is_down(p)}
    if skip:
        errors.append(f"skipped (down): {', '.join(sorted(skip))}")

    try:
        if "groq" in skip:
            raise ASRError("groq known down")
        result = await _call_groq_whisper(audio_bytes, safe_name, safe_ct)
        ai_status.record_success("groq")
        return result
    except Exception as exc:
        ai_status.record_failure("groq", exc=exc)
        errors.append(f"groq-whisper: {_describe(exc)}")

    try:
        if "gemini" in skip:
            raise ASRError("gemini known down")
        result = await _call_gemini_audio(audio_bytes, safe_ct)
        ai_status.record_success("gemini")
        return result
    except Exception as exc:
        ai_status.record_failure("gemini", exc=exc)
        errors.append(f"gemini-audio: {_describe(exc)}")

    if cloud_only:
        raise ai_status.CloudAIFailedError("; ".join(errors))

    # While the model is still loading (first run downloads it) or failed to load, the phone's own
    # transcript is used instead of waiting on it
    local_ready = _local_state["state"] not in ("loading", "failed") or not cleaned_hint
    if settings.enable_local_asr_fallback and local_ready:
        try:
            # CPU-bound (seconds): run in a worker thread so WebSockets and other requests keep working
            return await asyncio.to_thread(_call_local_faster_whisper, audio_bytes, ext)
        except Exception as exc:
            errors.append(f"local-whisper: {_describe(exc)}")

    if cleaned_hint:
        return ASRResult(
            transcript=cleaned_hint,
            provider="browser-speech-recognition",
            language="auto",
        )

    if any("NEEDS_WAV" in e for e in errors):
        # This computer's Whisper is ready but cannot decode webm / mp4 (PyAV blocked): the phone
        # converts the same recording to WAV and sends it again
        raise ASRError("NEEDS_WAV: send this recording as WAV; this computer cannot decode compressed audio")

    if settings.mock_ai_fallback or settings.keyless_fallback:
        # The phone reads this prefix and switches on its own speech recognition for the next try
        raise ASRError(
            "DEVICE_TRANSCRIPT_NEEDED: cloud speech-to-text is not working (" + "; ".join(errors)[:200] + "). "
            "The phone now recognises speech itself: record again, or type the handover."
        )

    raise ASRError("; ".join(errors))
