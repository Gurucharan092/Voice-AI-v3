"""Any recording -> 16 kHz mono float32, with clear errors for empty, silent or broken files."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Union

import numpy as np

SAMPLE_RATE = 16000
MIN_SECONDS = 0.3
# Loudest 20 ms frame below this level = nothing was recorded (microphone muted or blocked)
SILENCE_DBFS = -60.0
SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".mp4", ".aac", ".webm", ".ogg", ".opus", ".flac"}


class AudioError(ValueError):
    """The recording cannot be used. The message is safe to show to the paramedic."""


class EmptyAudioError(AudioError):
    """The file is empty, too short, or silent."""


class InvalidAudioError(AudioError):
    """The file is missing, unsupported, or cannot be decoded."""


@dataclass
class LoadedAudio:
    samples: np.ndarray
    duration_sec: float
    preprocess_ms: int
    decoder: str


def _with_ffmpeg(path: Path) -> np.ndarray:
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(path),
         "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-"],
        capture_output=True, timeout=120,
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise InvalidAudioError(f"Could not read the recording: {detail[-1] if detail else 'ffmpeg failed'}")
    return np.frombuffer(proc.stdout, dtype="<i2").astype(np.float32) / 32768.0


def _without_ffmpeg(path: Path) -> np.ndarray:
    """The app's existing decoder (plain WAV, or PyAV for compressed formats)."""
    from app.asr import _decode_audio_16k

    try:
        return _decode_audio_16k(str(path))
    except Exception as exc:
        raise InvalidAudioError(f"Could not read the recording: {type(exc).__name__}: {exc}") from exc


def _peak_dbfs(samples: np.ndarray) -> float:
    frame = SAMPLE_RATE // 50
    usable = samples[: len(samples) // frame * frame].reshape(-1, frame)
    rms = np.sqrt((usable ** 2).mean(axis=1)) if len(usable) else np.zeros(1)
    return float(20 * np.log10(rms.max() + 1e-9))


def load_audio(source: Union[str, Path, bytes], extension: str = ".wav") -> LoadedAudio:
    """Load a file path or raw bytes. The original file is only read, never changed."""
    started = time.perf_counter()
    if isinstance(source, (bytes, bytearray)):
        if not source:
            raise EmptyAudioError("The recording is empty.")
        with tempfile.NamedTemporaryFile(suffix=extension, delete=False) as tmp:
            tmp.write(source)
        try:
            return load_audio(Path(tmp.name))
        finally:
            Path(tmp.name).unlink(missing_ok=True)

    path = Path(source)
    if not path.is_file():
        raise InvalidAudioError(f"Recording not found: {path.name}")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise InvalidAudioError(f"Unsupported audio format: {path.suffix or 'no extension'}")
    if path.stat().st_size == 0:
        raise EmptyAudioError("The recording is empty.")

    if shutil.which("ffmpeg"):
        samples, decoder = _with_ffmpeg(path), "ffmpeg"
    else:
        samples, decoder = _without_ffmpeg(path), "built-in"
    duration = len(samples) / SAMPLE_RATE
    if duration < MIN_SECONDS:
        raise EmptyAudioError("The recording is too short.")
    if _peak_dbfs(samples) < SILENCE_DBFS:
        raise EmptyAudioError("The recording is silent. Check the microphone.")
    return LoadedAudio(samples, round(duration, 2), int((time.perf_counter() - started) * 1000), decoder)
