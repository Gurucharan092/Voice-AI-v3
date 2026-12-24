"""Local text-to-speech with Piper. A supporting feature: if it fails, the handover carries on.

A voice speaks only its own language, so Hindi or Tamil text is never sent to an English voice.
No Hindi or Tamil voice is switched on by default: docs/LOCAL_AI.md says what was found.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from app.config import get_settings

BACKEND_ROOT = Path(__file__).resolve().parents[2]
MAX_TEXT_CHARS = 1000
KEEP_FILES = 50  # older generated speech is removed so the folder cannot grow without limit
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "ta": "Tamil"}


class TTSError(RuntimeError):
    """Speech could not be generated. Never a reason to stop a handover."""


class UnsupportedLanguageError(TTSError):
    """No voice is set up for this language."""


class VoiceMissingError(TTSError):
    """Piper or its voice files are not installed."""


class SpeechResult(BaseModel):
    audio_path: str
    language: str
    voice: str
    audio_duration_sec: float
    tts_ms: int


def text_language(text: str) -> Optional[str]:
    """Language shown by the writing system, or None for English letters (could be any language)."""
    if re.search(r"[஀-௿]", text):
        return "ta"
    return "hi" if re.search(r"[ऀ-ॿ]", text) else None


def _under_backend(path: str) -> Path:
    p = Path(path).expanduser()
    return p if p.is_absolute() else BACKEND_ROOT / p


class TTSService:
    def __init__(self, voice_dir: Optional[str] = None, output_dir: Optional[str] = None,
                 voices: Optional[dict[str, str]] = None) -> None:
        s = get_settings()
        self.voice_dir = _under_backend(voice_dir or s.piper_voice_dir)
        self.output_dir = _under_backend(output_dir or s.tts_output_dir)
        self.voices = voices if voices is not None else {"en": s.piper_voice_en, "hi": s.piper_voice_hi, "ta": s.piper_voice_ta}
        self._loaded: dict[str, Any] = {}
        self._lock = threading.Lock()

    def status(self) -> dict[str, dict[str, Any]]:
        """Which languages have a voice downloaded."""
        return {lang: {"voice": name or None, "available": bool(name) and self.has_voice(name)}
                for lang, name in self.voices.items()}

    def has_voice(self, name: str) -> bool:
        return (self.voice_dir / f"{name}.onnx").is_file() and (self.voice_dir / f"{name}.onnx.json").is_file()

    def _voice(self, name: str) -> Any:
        if name not in self._loaded:
            if not self.has_voice(name):
                raise VoiceMissingError(f"Voice '{name}' is not downloaded. Run: python scripts/get_voice.py {name}")
            try:
                try:
                    from piper_tts import PiperVoice  # type: ignore  # the package's name from 1.9
                except ImportError:
                    from piper import PiperVoice  # type: ignore
            except ImportError as exc:
                raise VoiceMissingError("Piper is not installed. Run: pip install -r requirements-local.txt") from exc
            try:
                self._loaded[name] = PiperVoice.load(str(self.voice_dir / f"{name}.onnx"))
            except Exception as exc:
                raise TTSError(f"Voice '{name}' could not be loaded: {type(exc).__name__}: {exc}") from exc
        return self._loaded[name]

    def _remove_old_files(self) -> None:
        files = sorted(self.output_dir.glob("tts-*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[KEEP_FILES:]:
            try:
                old.unlink()
            except OSError:
                pass  # tidying up must never break speech

    def generate(self, text: str, language: str = "en") -> SpeechResult:
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            raise ValueError("There is no text to speak.")
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError(f"The text is too long (over {MAX_TEXT_CHARS} characters).")
        name = self.voices.get(language)
        if not name:
            raise UnsupportedLanguageError(f"No {LANGUAGE_NAMES.get(language, language)} voice is set up.")
        written_in = text_language(text)
        if written_in and written_in != language:
            raise UnsupportedLanguageError(
                f"This text is in {LANGUAGE_NAMES[written_in]}; the {LANGUAGE_NAMES.get(language, language)} voice cannot read it.")

        started = time.perf_counter()
        with self._lock:
            voice = self._voice(name)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            path = self.output_dir / f"tts-{uuid.uuid4().hex[:12]}.wav"
            try:
                with wave.open(str(path), "wb") as out:
                    # Placeholder format (Piper sets its own): closing without one hides the real error
                    out.setnchannels(1)
                    out.setsampwidth(2)
                    out.setframerate(22050)
                    voice.synthesize_wav(text, out)
                with wave.open(str(path), "rb") as made:
                    duration = made.getnframes() / made.getframerate()
            except Exception as exc:
                raise TTSError(f"Speech could not be generated: {type(exc).__name__}: {exc}") from exc
        if duration <= 0:
            raise TTSError("Piper produced an empty file.")
        self._remove_old_files()
        return SpeechResult(audio_path=str(path), language=language, voice=name,
                            audio_duration_sec=round(duration, 2), tts_ms=int((time.perf_counter() - started) * 1000))


_service: Optional[TTSService] = None


def get_tts_service() -> TTSService:
    global _service
    if _service is None:
        _service = TTSService()
    return _service
