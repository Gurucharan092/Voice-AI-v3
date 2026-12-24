"""Audio loading, the speech service around Whisper, and the scoring used in scripts/check_asr.py."""

import wave
from types import SimpleNamespace as NS

import numpy as np
import pytest

from app.services.asr_service import (ASRService, ModelUnavailableError, Segment, TranscriptionError, Word,
                                      dropped_warnings, foreign_script_warnings, garbled_warnings, join_spans, split_long)
from app.utils.audio_utils import EmptyAudioError, InvalidAudioError, load_audio
from app.utils.text_metrics import number_accuracy, word_error_rate


def write_wav(path, samples, rate=48000, channels=2):
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(np.repeat(data, channels).tobytes())
    return path


@pytest.fixture
def tone(tmp_path):
    t = np.linspace(0, 1, 48000, endpoint=False)
    return write_wav(tmp_path / "tone.wav", 0.3 * np.sin(2 * np.pi * 440 * t))


def fake_service(text=" BP 146 by 84", ratio=1.2, error=None):
    class FakeModel:
        def detect_language(self, audio, **options):
            return "en", 0.99, [("ur", 0.995), ("en", 0.99), ("hi", 0.01)]

        def transcribe(self, audio, **options):
            self.options = options
            if error:
                raise error
            words = [NS(word=" BP", start=0, end=0.2, probability=0.9), NS(word=" 146", start=0.2, end=0.5, probability=0.3)]
            seg = NS(start=0, end=1, text=text, avg_logprob=-0.2, no_speech_prob=0.01, compression_ratio=ratio, words=words)
            return iter([seg] if text else []), NS(language="en", language_probability=0.99)

    s = ASRService(model_name="fake")
    s._model = FakeModel()
    return s


def test_48k_stereo_becomes_16k_mono_and_the_original_is_unchanged(tone):
    before = tone.read_bytes()
    audio = load_audio(tone)
    assert len(audio.samples) == 16000 and audio.samples.dtype == np.float32 and audio.duration_sec == 1.0
    assert tone.read_bytes() == before


def test_works_without_ffmpeg(tone, monkeypatch):
    monkeypatch.setattr("app.utils.audio_utils.shutil.which", lambda _: None)
    assert load_audio(tone).decoder == "built-in"


def test_bytes_are_accepted(tone):
    assert load_audio(tone.read_bytes(), extension=".wav").duration_sec == 1.0


def test_unusable_recordings(tmp_path):
    (tmp_path / "empty.wav").write_bytes(b"")
    (tmp_path / "broken.wav").write_bytes(b"this is not audio" * 50)
    (tmp_path / "notes.txt").write_text("hello")
    write_wav(tmp_path / "silent.wav", np.zeros(48000))
    write_wav(tmp_path / "short.wav", np.ones(2000) * 0.3)
    for name in ("empty.wav", "silent.wav", "short.wav"):
        with pytest.raises(EmptyAudioError):
            load_audio(tmp_path / name)
    for name in ("broken.wav", "notes.txt", "not-there.wav"):
        with pytest.raises(InvalidAudioError):
            load_audio(tmp_path / name)


def test_transcription_keeps_the_text_and_lists_doubtful_words(tone):
    r = fake_service().transcribe(tone, language="en")
    assert r.text == "BP 146 by 84" and r.language_requested == "en" and r.file_name == "tone.wav"
    assert [w.text for w in r.uncertain_words] == ["146"]
    assert r.warnings == [] and r.asr_ms >= 0 and r.model == "fake"


def test_no_hint_is_given_to_whisper(tone):
    """The old hint made Whisper invent '52-year-old male' on GH_TEST_002."""
    s = fake_service()
    s.transcribe(tone)
    assert "initial_prompt" not in s._model.options and "hotwords" not in s._model.options


def test_pieces_are_cut_at_pauses():
    pieces = join_spans([(0, 5), (6, 10), (11, 14), (14.1, 20)], 12, 20)
    assert [(round(a, 1), round(b, 1)) for a, b in pieces] == [(0, 10.2), (10.8, 20)]


def test_speech_without_a_pause_is_cut_at_its_quietest_moment():
    """GH_TEST_005: a fixed cut split "நூத்தி நாலு" (104) and the blood pressure was lost."""
    samples = np.ones(20 * 16000, dtype=np.float32) * 0.3
    samples[int(9.0 * 16000):int(9.3 * 16000)] = 0.01
    (a, cut), (again, end) = split_long([(0.0, 20.0)], samples, 12)
    assert (a, end) == (0.0, 20.0) and cut == again and 9.0 <= cut <= 9.3


def test_times_are_right_after_cutting_into_pieces(tone, monkeypatch):
    monkeypatch.setattr("app.services.asr_service._speech_spans", lambda _: [(0.0, 0.4), (0.6, 1.0)])
    s = fake_service()
    s.piece_seconds = 0.5
    assert len(s.transcribe(tone, language="en").segments) == 1  # English is not cut
    r = s.transcribe(tone, language="ta")
    assert [x.start for x in r.segments] == [0.0, 0.5] and s._model.options["max_new_tokens"] < 40


def test_tamil_can_use_its_own_model(tone):
    s = fake_service(text="main")
    s.by_language, s._others = {"ta": "tamil-model"}, {"tamil-model": fake_service(text="வணக்கம்")._model}
    r = s.transcribe(tone, language="ta")
    assert (r.text, r.model) == ("வணக்கம்", "tamil-model")
    assert s.transcribe(tone, language="en").model == "fake"


def routed(monkeypatch, opened, broken=()):
    s = fake_service(text="main")
    s.by_language, s.other_device = {"hi": "hindi-model", "ta": "tamil-model"}, "mps"

    def open_model(name, device):
        opened.append((name, device))
        if (name, device) in broken or name in broken:
            raise ModelUnavailableError("no")
        return fake_service(text=f"{name} {device}")._model

    monkeypatch.setattr(s, "_open", open_model)
    return s


def test_only_one_large_model_is_kept(tone, monkeypatch):
    opened = []
    s = routed(monkeypatch, opened)
    assert s.transcribe(tone, language="hi").device == "mps"
    s.transcribe(tone, language="hi")
    s.transcribe(tone, language="ta")
    assert opened == [("hindi-model", "mps"), ("tamil-model", "mps")] and list(s._others) == ["tamil-model"]


def test_cpu_takes_over_when_the_gpu_does_not_load(tone, monkeypatch):
    r = routed(monkeypatch, [], broken=[("tamil-model", "mps")]).transcribe(tone, language="ta")
    assert (r.device, r.compute_type, r.model) == ("cpu", "int8", "tamil-model")


def test_cpu_takes_over_when_the_gpu_fails_midway(tone, monkeypatch):
    monkeypatch.setattr("app.services.asr_service._speech_spans", lambda _: [(0.0, 1.0)])
    s = routed(monkeypatch, [])
    s._others["tamil-model"] = fake_service(error=RuntimeError("gpu"))._model
    assert s.transcribe(tone, language="ta").device == "cpu"


def test_a_weaker_model_is_never_used_silently(tone, monkeypatch):
    r = routed(monkeypatch, [], broken=["tamil-model"]).transcribe(tone, language="ta")
    assert r.model == "fake" and "weaker one was used" in r.warnings[0]


def test_words_invented_in_the_silence_after_a_piece_are_ignored(tone, monkeypatch):
    monkeypatch.setattr("app.services.asr_service._speech_spans", lambda _: [(0.0, 1.0)])
    s = fake_service()
    real = s._model.transcribe

    def two_windows(audio, **options):
        (first,), info = real(audio, **options)
        return iter([NS(**{**vars(first), "seek": 0}), NS(**{**vars(first), "text": "நான் செய்துவிட்டேன்", "seek": 90})]), info

    s._model.transcribe = two_windows
    assert s.transcribe(tone, language="ta").text == "BP 146 by 84"


def test_wrong_language_choice_is_reported(tone):
    assert "sounds like English" in fake_service().transcribe(tone, language="ta").warnings[0]
    assert fake_service().transcribe(tone, language="en").warnings == []


def test_a_repeating_loop_is_reported(tone):
    assert "may be missing" in fake_service(ratio=18.4).transcribe(tone).warnings[0]


def test_dropped_speech_is_reported():
    """GH_TEST_005: the sentence with the blood glucose was spoken but never written."""
    seg = Segment(start=0, end=20, text="x", avg_logprob=0, no_speech_prob=0,
                  words=[Word(text="a", start=0, end=5, probability=1), Word(text="b", start=12, end=20, probability=1)])
    assert dropped_warnings([seg], [(0, 20)]) == ["Speech between 5 s and 12 s was not written down. Please check the recording."]
    assert dropped_warnings([seg], [(0, 5), (12, 20)]) == []


def test_letters_from_other_languages_are_reported():
    assert foreign_script_warnings("சாப்டாமல்ிருந்தா간 ஒரு 32") and foreign_script_warnings("அவர் настолько")
    assert not foreign_script_warnings("BP 104, பல்ஸ் 102, पल्स 105, café")


def test_garbled_stretch_is_reported():
    def seg(p):
        return Segment(start=0, end=12, text="x", avg_logprob=0, no_speech_prob=0,
                       words=[Word(text="a", start=i, end=i + 1, probability=p if i % 2 else 0.9) for i in range(12)])

    assert "unsure" in garbled_warnings([seg(0.2)])[0] and garbled_warnings([seg(0.8)]) == []


def test_failures_are_clear(tone):
    with pytest.raises(EmptyAudioError, match="No speech"):
        fake_service(text="").transcribe(tone)
    with pytest.raises(TranscriptionError, match="boom"):
        fake_service(error=RuntimeError("boom")).transcribe(tone)
    with pytest.raises(ValueError):
        fake_service().transcribe(tone, language="fr")


def test_missing_engine(monkeypatch):
    def missing():
        raise ImportError

    monkeypatch.setattr("app.asr._import_faster_whisper", missing)
    with pytest.raises(ModelUnavailableError, match="pip install"):
        ASRService(model_name="small").load()


def test_scores():
    ref = "He is a known diabetic. Blood pressure is 146 over 84, SpO2 is 93 percent"
    assert word_error_rate(ref, "He's a known diabetic blood pressure is 146/84 SPO2 is 93%") == 0
    assert word_error_rate("a b c d", "a x c d") == 0.25
    n = number_accuracy(ref, "known diabetic. Blood pressure is 140 over 84, SpO2 is 93 percent")
    assert (n["correct"], n["total"], n["missing"], n["extra"]) == (2, 3, ["146"], ["140"])
