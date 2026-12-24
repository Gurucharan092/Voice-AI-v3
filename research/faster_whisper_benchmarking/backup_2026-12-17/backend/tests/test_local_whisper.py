"""Option 1 fallback: this computer's own Whisper (faster-whisper) when the cloud keys fail."""

import shutil
import subprocess
from pathlib import Path

import pytest

from app import ai_status, asr
from app.config import get_settings

ROOT = Path(__file__).resolve().parents[2]


class FakeSegment:
    def __init__(self, text: str):
        self.text = text


class FakeInfo:
    language = "en"


class FakeModel:
    def __init__(self):
        self.audio = None
        self.kwargs = {}

    def transcribe(self, audio, **kwargs):
        self.audio, self.kwargs = audio, kwargs
        return iter([FakeSegment(" 48 year male, chest pain"), FakeSegment(" BP 90 by 60. ")]), FakeInfo()


def _webm(tmp_path: Path) -> bytes:
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")
    out = tmp_path / "clip.webm"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ROOT / "test-audio/clips/EN-01.mp3"),
                    "-c:a", "libopus", "-ac", "1", str(out)], check=True)
    return out.read_bytes()


def test_phone_recordings_decode_to_16k_mono_without_faster_whispers_loader(tmp_path):
    pytest.importorskip("av")
    np = pytest.importorskip("numpy")
    path = tmp_path / "clip.webm"
    path.write_bytes(_webm(tmp_path))
    audio = asr._decode_audio_16k(str(path))
    assert audio.dtype == np.float32 and audio.ndim == 1
    assert 13.5 < len(audio) / 16000 < 15.0  # the 14 s test clip
    assert 0.1 < float(abs(audio).max()) <= 1.0


def test_local_whisper_gets_decoded_audio_and_clinical_prompt(tmp_path, monkeypatch):
    pytest.importorskip("av")
    model = FakeModel()
    monkeypatch.setattr(asr, "_get_local_whisper_model", lambda _name: model)
    out = asr._call_local_faster_whisper(_webm(tmp_path), ".webm")
    assert out.transcript == "48 year male, chest pain BP 90 by 60."
    assert out.provider == "local-faster-whisper"
    assert model.audio.dtype.name == "float32"  # an array, never a file path for faster-whisper to open
    assert model.kwargs["vad_filter"] is True and "BP" in model.kwargs["initial_prompt"]


@pytest.mark.asyncio
async def test_dead_cloud_keys_go_straight_to_local_whisper(tmp_path, monkeypatch):
    """Once a key is known to be dead, do not wait for it again: this computer's Whisper takes over."""
    monkeypatch.setenv("GROQ_API_KEY", "gsk_revoked")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_spent")
    monkeypatch.setenv("ENABLE_LOCAL_ASR_FALLBACK", "true")
    get_settings.cache_clear()
    calls: list[str] = []

    async def dead_groq(*_a, **_k):
        calls.append("groq")
        raise asr.ASRError("Groq Whisper HTTP 401: invalid_api_key")

    async def dead_gemini(*_a, **_k):
        calls.append("gemini")
        raise asr.ASRError("Gemini Audio HTTP 429: quota")

    def local(_audio, _ext):
        calls.append("local")
        return asr.ASRResult(transcript="pulse 118", provider="local-faster-whisper", language="en")

    monkeypatch.setattr(asr, "_call_groq_whisper", dead_groq)
    monkeypatch.setattr(asr, "_call_gemini_audio", dead_gemini)
    monkeypatch.setattr(asr, "_call_local_faster_whisper", local)
    monkeypatch.setattr(asr, "local_asr_available", lambda: True)

    first = await asr.transcribe_audio(b"audio", "h.webm", "audio/webm")
    assert first.provider == "local-faster-whisper" and calls == ["groq", "gemini", "local"]
    second = await asr.transcribe_audio(b"audio", "h.webm", "audio/webm")
    assert second.transcript == "pulse 118" and calls[3:] == ["local"]  # no second wait on dead keys
    assert ai_status.snapshot()["mode"] == "fallback"


def test_health_says_whether_local_whisper_is_ready(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_ASR_FALLBACK", "false")
    get_settings.cache_clear()
    assert asr.local_asr_status()["state"] == "off"
    monkeypatch.setenv("ENABLE_LOCAL_ASR_FALLBACK", "true")
    get_settings.cache_clear()
    monkeypatch.setattr(asr, "local_asr_available", lambda: True)
    monkeypatch.setattr(asr, "_local_state", {"state": "ready", "detail": "Whisper 'small'"})
    assert asr.local_asr_status() == {"state": "ready", "detail": "Whisper 'small'"}


@pytest.mark.asyncio
async def test_phone_transcript_is_used_while_local_whisper_is_still_loading(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_ASR_FALLBACK", "true")
    get_settings.cache_clear()

    def must_not_wait(*_a):
        raise AssertionError("would block until the model has downloaded")

    monkeypatch.setattr(asr, "_call_local_faster_whisper", must_not_wait)
    monkeypatch.setattr(asr, "_local_state", {"state": "loading", "detail": "downloading"})
    out = await asr.transcribe_audio(b"audio", "h.webm", "audio/webm", "pulse 118")
    assert out.transcript == "pulse 118" and out.provider == "browser-speech-recognition"


def test_large_models_decode_greedy_on_cpu_unless_set(monkeypatch):
    monkeypatch.setenv("LOCAL_WHISPER_MODEL", "large-v3-turbo")
    get_settings.cache_clear()
    assert asr.local_whisper_beam_size() == 1
    monkeypatch.setenv("LOCAL_WHISPER_BEAM_SIZE", "3")
    get_settings.cache_clear()
    assert asr.local_whisper_beam_size() == 3
    monkeypatch.delenv("LOCAL_WHISPER_BEAM_SIZE")
    monkeypatch.setenv("LOCAL_WHISPER_MODEL", "small")
    get_settings.cache_clear()
    assert asr.local_whisper_beam_size() == 5
    assert asr.local_whisper_threads() >= 4


def _wav(path: Path, rate: int = 44100, channels: int = 2, seconds: float = 1.0) -> Path:
    import wave

    np = pytest.importorskip("numpy")
    t = np.arange(int(rate * seconds)) / rate
    tone = (0.5 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2")
    frames = np.repeat(tone[:, None], channels, axis=1).tobytes()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(frames)
    return path


def test_wav_needs_no_audio_library(tmp_path, monkeypatch):
    """Windows Smart App Control blocks PyAV's DLLs: WAV must still decode, with Python alone."""
    monkeypatch.setattr(asr, "_av_usable", False)
    audio = asr._decode_audio_16k(str(_wav(tmp_path / "rec.wav")))
    assert audio.dtype.name == "float32" and abs(len(audio) - 16000) <= 1  # 44.1 kHz stereo -> 16 kHz mono
    assert 0.45 < float(abs(audio).max()) < 0.55


def test_compressed_audio_without_pyav_or_ffmpeg_asks_for_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(asr, "_av_usable", False)
    monkeypatch.setattr("shutil.which", lambda _name: None)
    path = tmp_path / "rec.webm"
    path.write_bytes(b"\x1a\x45\xdf\xa3" + b"\x00" * 64)
    with pytest.raises(asr.ASRError, match="NEEDS_WAV"):
        asr._decode_audio_16k(str(path))


def test_faster_whisper_loads_when_pyav_is_blocked():
    """Simulate the blocked DLL in a fresh interpreter: faster-whisper still imports via the stand-in."""
    pytest.importorskip("faster_whisper")
    import sys

    code = (
        "import sys; sys.modules['av'] = None\n"  # any 'import av' now raises ImportError, like a blocked DLL
        "import os; os.environ['ENABLE_LOCAL_ASR_FALLBACK'] = 'true'\n"
        "from app import asr\n"
        "assert asr._pyav_usable() is False\n"
        "assert asr.local_asr_available() is True\n"
        "assert asr._import_faster_whisper().WhisperModel\n"
        "print('ok')\n"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                         capture_output=True, text=True)
    assert out.stdout.strip() == "ok", out.stderr
