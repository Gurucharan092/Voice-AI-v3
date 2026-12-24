"""Speech output: right language only, clear errors, and real speech when a voice is installed."""

import wave

import pytest

from app.services.tts_service import TTSError, TTSService, UnsupportedLanguageError, VoiceMissingError

MESSAGE = "Patient information has been recorded. Please review the extracted details before sending the handover."


class FakeVoice:
    def synthesize_wav(self, text, out):
        out.setnchannels(1); out.setsampwidth(2); out.setframerate(22050)
        out.writeframes(b"\x00\x01" * 22050)


@pytest.fixture
def service(tmp_path):
    s = TTSService(voice_dir=str(tmp_path / "voices"), output_dir=str(tmp_path / "out"), voices={"en": "voice-en", "hi": "", "ta": ""})
    s._loaded["voice-en"] = FakeVoice()
    return s


def test_speech_is_saved_and_timed(service):
    r = service.generate(MESSAGE)
    assert r.audio_duration_sec == 1.0 and r.tts_ms >= 0
    with wave.open(r.audio_path) as w:
        assert w.getnframes() == 22050


@pytest.mark.parametrize("text, language", [("मरीज़ की जानकारी", "hi"), ("நோயாளி", "ta"), ("मरीज़ की जानकारी", "en"), ("நோயாளி", "en")])
def test_english_voice_never_reads_hindi_or_tamil(service, text, language):
    with pytest.raises(UnsupportedLanguageError):
        service.generate(text, language)


def test_missing_voice_says_what_to_run(service):
    service._loaded.clear()
    with pytest.raises(VoiceMissingError, match="get_voice.py"):
        service.generate(MESSAGE)
    assert service.status()["en"]["available"] is False


def test_empty_and_long_text(service):
    for text in ("  ", "x" * 1001):
        with pytest.raises(ValueError):
            service.generate(text)


def test_engine_failure_is_a_tts_error(service):
    class Broken:
        def synthesize_wav(self, text, out):
            raise RuntimeError("boom")

    service._loaded["voice-en"] = Broken()
    with pytest.raises(TTSError, match="boom"):
        service.generate(MESSAGE)


def test_old_files_are_removed(service, monkeypatch):
    monkeypatch.setattr("app.services.tts_service.KEEP_FILES", 2)
    for _ in range(4):
        service.generate("ok")
    assert len(list(service.output_dir.glob("tts-*.wav"))) == 2


def test_real_piper_voice(tmp_path):
    real = TTSService(output_dir=str(tmp_path))
    if not real.status()["en"]["available"]:
        pytest.skip("no Piper voice downloaded: python scripts/get_voice.py")
    assert 3 < real.generate(MESSAGE).audio_duration_sec < 12
