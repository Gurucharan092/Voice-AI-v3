"""Local speech-to-text with Faster-Whisper. Runs on this computer's CPU; no cloud, no API key.

English uses Whisper Small on the CPU with INT8 weights. Hindi and Tamil use larger models, on the Mac's GPU
when there is one. That GPU support is experimental, so the CPU takes over if it does not load.

No vocabulary hint is given to Whisper by default. Measured on GH_TEST_002 with Whisper Small: the
app's older hint (LOCAL_ASR_PROMPT in app/asr.py) made Whisper write "52-year-old male", which was
never spoken, and a plain word list made it drop the blood sugar reading.
"""

from __future__ import annotations

import logging
import platform
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional, Union

from pydantic import BaseModel, Field

from app.config import get_settings
from app.utils.audio_utils import AudioError, EmptyAudioError, InvalidAudioError, load_audio  # noqa: F401

log = logging.getLogger(__name__)

# Below this probability a word is listed for the paramedic to check
UNCERTAIN_WORD_PROBABILITY = 0.5
LANGUAGES = ("en", "hi", "ta")
# Whisper's own sign of a runaway loop ("வணக்கம் வணக்கம் வணக்கம் ..."). Real speech in that stretch may
# be missing from the transcript. Seen with Whisper Small on Hindi and Tamil recordings.
LOOP_COMPRESSION_RATIO = 2.4
# Speech was heard for this long but no words were written: something was probably dropped
DROPPED_SPEECH_SECONDS = 2.0
# A stretch of this many words, half of them doubtful, is probably not what was said
GARBLED_WINDOW = 10
# Most tokens Whisper may write per second of audio. Fast Hindi / Tamil needs about 12; a loop needs far more.
MAX_TOKENS_PER_SECOND = 20


class ModelUnavailableError(RuntimeError):
    """Faster-Whisper is not installed, or the model could not be loaded."""


class TranscriptionError(RuntimeError):
    """The model ran but failed."""


def _apple_silicon() -> bool:
    return sys.platform == "darwin" and platform.machine() == "arm64"


def _compute_type(device: str) -> str:
    return "int8" if device == "cpu" else "float16"


class Word(BaseModel):
    text: str
    start: float
    end: float
    probability: float


class Segment(BaseModel):
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float
    compression_ratio: float = 0.0
    words: list[Word] = Field(default_factory=list)


class Transcription(BaseModel):
    file_name: str
    text: str  # exactly what Whisper wrote: never cleaned up
    english_text: Optional[str] = None  # Hindi and Tamil only: the second listen, written in English by the main model
    second_listen_ms: int = 0
    language: str
    language_probability: float
    language_requested: Optional[str] = None  # None = detected automatically
    segments: list[Segment] = Field(default_factory=list)
    uncertain_words: list[Word] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)  # e.g. part of the speech may be missing
    audio_duration_sec: float
    preprocess_ms: int
    asr_ms: int
    real_time_factor: float  # below 1.0 = faster than real time
    model: str
    compute_type: str = "int8"
    device: str = "cpu"
    beam_size: int


PIECES_FOR = ("hi", "ta")
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "ta": "Tamil"}


def language_warnings(chosen: Optional[str], heard_as: str, probability: float) -> list[str]:
    if not chosen or chosen == heard_as or probability < 0.6:
        return []
    return [f"You chose {LANGUAGE_NAMES[chosen]}, but this sounds like {LANGUAGE_NAMES[heard_as]}. "
            f"Try again with {LANGUAGE_NAMES[heard_as]} or Detect."]


def split_long(speech: list[tuple[float, float]], samples: Any, longest: float) -> list[tuple[float, float]]:
    """Cut speech without a clear pause at its quietest moment, so "நூத்தி நாலு" (104) is not cut in half."""
    import numpy as np

    out: list[tuple[float, float]] = []
    for start, end in speech:
        while end - start > longest:
            low, step = start + longest / 2, 0.05
            starts = [low + i * step for i in range(int((longest / 2 - 0.2) / step))]
            loudness = [float(np.mean(samples[int(t * 16000):int((t + 0.2) * 16000)] ** 2)) for t in starts]
            cut = starts[int(np.argmin(loudness))] + 0.1
            out.append((start, cut))
            start = cut
        out.append((start, end))
    return out


def join_spans(speech: list[tuple[float, float]], longest: float, total: float) -> list[tuple[float, float]]:
    """Join neighbouring bits of speech into pieces no longer than `longest`."""
    pieces: list[list[float]] = []
    for start, end in speech:
        if pieces and end - pieces[-1][0] <= longest:
            pieces[-1][1] = end
        else:
            pieces.append([start, end])
    pad = 0.2
    out = []
    for i, (a, b) in enumerate(pieces):  # a little silence on each side, but never a neighbour's words
        before = pieces[i - 1][1] if i else 0.0
        after = pieces[i + 1][0] if i + 1 < len(pieces) else total
        out.append((max(a - pad, (a + before) / 2 if i else 0.0, 0.0), min(b + pad, (b + after) / 2 if i + 1 < len(pieces) else total)))
    return out


def loop_warnings(segments: list[Segment]) -> list[str]:
    stuck = [s for s in segments if s.compression_ratio > LOOP_COMPRESSION_RATIO]
    if not stuck:
        return []
    return [f"Whisper repeated itself between {min(s.start for s in stuck):.0f} s and {max(s.end for s in stuck):.0f} s. "
            "Speech there may be missing. Please check the recording."]


def garbled_warnings(segments: list[Segment]) -> list[str]:
    words = [w for s in segments for w in s.words]
    bad = [words[i:i + GARBLED_WINDOW] for i in range(len(words) - GARBLED_WINDOW + 1)
           if sum(w.probability < UNCERTAIN_WORD_PROBABILITY for w in words[i:i + GARBLED_WINDOW]) >= GARBLED_WINDOW / 2]
    if not bad:
        return []
    return [f"Whisper was unsure of most words between {bad[0][0].start:.0f} s and {bad[-1][-1].end:.0f} s. "
            "Please check that part."]


def foreign_script_warnings(text: str) -> list[str]:
    """Korean, Cyrillic or Kannada letters in an Indian handover mean Whisper lost track."""
    odd = {c for c in text if c.isalpha() and not (c.isascii() or "\u0900" <= c <= "\u097F" or "\u0B80" <= c <= "\u0BFF" or c in "éèêàçñöü")}
    return ["The transcript contains letters from other languages, so parts of it are wrong. Please check all of it."] if odd else []


def dropped_warnings(segments: list[Segment], speech: list[tuple[float, float]]) -> list[str]:
    """Compare where speech was detected with where words were written."""
    words = sorted((w.start, w.end) for s in segments for w in s.words)
    out = []
    for start, end in speech:
        at = start
        for a, b in [w for w in words if w[1] > start and w[0] < end] + [(end, end)]:
            if a - at >= DROPPED_SPEECH_SECONDS:
                out.append(f"Speech between {at:.0f} s and {a:.0f} s was not written down. Please check the recording.")
            at = max(at, b)
    return out


def _speech_spans(samples: Any) -> list[tuple[float, float]]:
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        found = get_speech_timestamps(samples, VadOptions(min_silence_duration_ms=300, speech_pad_ms=0))
        return [(s["start"] / 16000, s["end"] / 16000) for s in found]
    except Exception:
        log.warning("Speech detection for the dropped-speech check failed", exc_info=True)
        return []


def downloaded_model(name: str) -> Optional[str]:
    """Where a downloaded model is on this computer, or None. Never uses the internet."""
    if Path(name).is_dir():
        return name
    try:
        from faster_whisper.utils import download_model

        folder = download_model(name, local_files_only=True)
    except Exception:  # not downloaded, or Faster-Whisper is not installed
        return None
    return folder if (Path(folder) / "model.bin").exists() else None


def local_pipeline_ready() -> bool:
    """Can this server take over a recording when cloud AI fails? Without Ollama it still can: the numbers
    are filled in and the paramedic is told. ENABLE_LOCAL_ASR_FALLBACK keeps the older fallback instead."""
    s = get_settings()
    if not s.local_pipeline_fallback or s.enable_local_asr_fallback:
        return False
    from app.asr import _import_faster_whisper

    try:
        _import_faster_whisper()
    except Exception:
        return False
    return downloaded_model(s.local_whisper_model) is not None


class ASRService:
    """Loads the model once, on first use, and runs one transcription at a time."""

    def __init__(self, model_name: Optional[str] = None, beam_size: Optional[int] = None,
                 cpu_threads: Optional[int] = None, piece_seconds: Optional[float] = None, device: Optional[str] = None) -> None:
        from app.asr import local_whisper_beam_size, local_whisper_threads

        self.model_name = model_name or get_settings().local_whisper_model
        self.beam_size = beam_size or local_whisper_beam_size()
        self.cpu_threads = cpu_threads or local_whisper_threads()
        self.piece_seconds = get_settings().local_whisper_piece_seconds if piece_seconds is None else piece_seconds
        self.device = device or get_settings().local_whisper_device
        self.load_ms: Optional[int] = None
        # An explicit model (tests, comparisons) is used for every language
        s = get_settings()
        self.by_language = {} if model_name else {k: v for k, v in (("hi", s.local_whisper_model_hi), ("ta", s.local_whisper_model_ta)) if v}
        self._model: Any = None  # the main model; also detects the language
        self._others: dict[str, Any] = {}  # at most one: two large models do not fit beside Ollama in 16 GB
        wanted = device or s.local_whisper_device_hi_ta
        self.other_device = ("mps" if _apple_silicon() else "cpu") if wanted == "auto" else wanted
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        with self._lock:
            self._load_locked()

    def _load_locked(self) -> None:
        if self._model is None:
            started = time.perf_counter()
            self._model = self._open(self.model_name, self.device)
            self.load_ms = int((time.perf_counter() - started) * 1000)

    def _model_for(self, language: str) -> tuple[Any, str, str, list[str]]:
        """(model, its name, where it runs, warnings)"""
        name = self.by_language.get(language, self.model_name)
        if name == self.model_name:
            return self._model, name, self.device, []
        if name not in self._others:
            self._others.clear()
            try:
                self._others[name] = self._open(name, self.other_device)
            except ModelUnavailableError as exc:
                if self.other_device != "cpu":
                    log.warning("The GPU could not be used, trying the CPU: %s", exc)
                    self.other_device = "cpu"
                    return self._model_for(language)
                log.warning("%s", exc)
                return self._model, self.model_name, self.device, [
                    f"The {LANGUAGE_NAMES[language]} speech model could not be loaded, so a weaker one was used. Please check everything."]
        return self._others[name], name, self.other_device, []

    def _open(self, name: str, device: str) -> Any:
        from app.asr import _import_faster_whisper

        try:
            whisper = _import_faster_whisper()
        except Exception as exc:
            raise ModelUnavailableError(
                "Faster-Whisper is not installed. Run: pip install -r requirements-local.txt"
            ) from exc
        try:
            # A model that is already here loads without asking the internet for anything
            return whisper.WhisperModel(downloaded_model(name) or name, device=device, compute_type=_compute_type(device), cpu_threads=self.cpu_threads)
        except Exception as exc:
            raise ModelUnavailableError(
                f"Could not load the Whisper model '{name}' "
                f"(the first run needs internet to download it): {type(exc).__name__}: {exc}"
            ) from exc

    def unload(self) -> None:
        """Free the model's memory (used when comparing several models)."""
        with self._lock:
            self._model = None
            self._others.clear()

    def transcribe(self, source: Union[str, Path, bytes], language: Optional[str] = None,
                   file_name: Optional[str] = None, extension: str = ".wav",
                   word_timestamps: bool = True) -> Transcription:
        """Transcribe a file or raw bytes. language: "en", "hi", "ta", or None to detect it."""
        if language is not None and language not in LANGUAGES:
            raise ValueError(f"Unsupported language '{language}'. Use one of {LANGUAGES}, or None to detect it.")
        name = file_name or (Path(source).name if not isinstance(source, (bytes, bytearray)) else f"recording{extension}")
        audio = load_audio(source, extension=extension)

        with self._lock:
            self._load_locked()
            started = time.perf_counter()
            try:
                heard_as, heard_probability = self._detect(audio.samples)
                spoken = language or heard_as
                model, used, device, problems = self._model_for(spoken)
                speech = _speech_spans(audio.samples) if self.piece_seconds and spoken in PIECES_FOR else []
                if speech:
                    try:
                        segments = self._in_pieces(model, audio.samples, speech, spoken, word_timestamps)
                    except Exception:
                        if device == "cpu":
                            raise
                        log.warning("Transcription on the GPU failed; using the CPU from now on", exc_info=True)
                        self.other_device = "cpu"
                        self._others.clear()
                        model, used, device, problems = self._model_for(spoken)
                        segments = self._in_pieces(model, audio.samples, speech, spoken, word_timestamps)
                else:
                    raw_segments, _ = model.transcribe(
                        audio.samples, language=spoken, beam_size=self.beam_size, vad_filter=True,
                        word_timestamps=word_timestamps,
                        condition_on_previous_text=False,  # a mishearing must not spread to later windows
                    )
                    segments = [self._segment(s) for s in raw_segments]  # decoding happens while iterating
            except ModelUnavailableError:
                raise
            except Exception as exc:
                log.exception("Transcription of %s failed", name)
                raise TranscriptionError(f"Transcription failed: {type(exc).__name__}: {exc}") from exc
            asr_ms = int((time.perf_counter() - started) * 1000)
            english, again = None, time.perf_counter()
            if spoken in PIECES_FOR and segments and get_settings().local_second_listen:
                english = self._in_english(audio.samples, spoken)
            second_ms = int((time.perf_counter() - again) * 1000) if english else 0

        text = " ".join(s.text for s in segments).strip()
        if not text:
            raise EmptyAudioError("No speech was found in the recording.")
        return Transcription(
            file_name=name,
            text=text,
            english_text=english,
            second_listen_ms=second_ms,
            language=spoken,
            language_probability=1.0 if language else round(heard_probability, 3),
            language_requested=language,
            segments=segments,
            uncertain_words=[w for s in segments for w in s.words if w.probability < UNCERTAIN_WORD_PROBABILITY],
            warnings=problems + language_warnings(language, heard_as, heard_probability) + loop_warnings(segments) + garbled_warnings(segments) + foreign_script_warnings(text)
            + (dropped_warnings(segments, _speech_spans(audio.samples)) if word_timestamps else []),
            audio_duration_sec=audio.duration_sec,
            preprocess_ms=audio.preprocess_ms,
            asr_ms=asr_ms,
            real_time_factor=round(asr_ms / 1000 / audio.duration_sec, 2),
            model=used,
            device=device,
            compute_type=_compute_type(device),
            beam_size=self.beam_size,
        )

    def _detect(self, samples: Any) -> tuple[str, float]:
        """Best of English, Hindi and Tamil: a guess such as Urdu or Malayalam is never useful here."""
        _, _, ranked = self._model.detect_language(audio=samples, vad_filter=True)
        return max(((code, float(p)) for code, p in ranked if code in LANGUAGES), key=lambda x: x[1], default=("en", 0.0))

    def _in_english(self, samples: Any, spoken: str) -> Optional[str]:
        """The Tamil model lost "he is diabetic" and "by" in a blood pressure; the main model, asked for English, kept
        them. It makes other mistakes, so it only ever checks and adds. A failure here must not cost the transcript."""
        if "turbo" in self.model_name or self.model_name.endswith(".en"):
            return None  # these cannot translate
        try:
            seconds = self.piece_seconds or 12.0
            out = []
            for start, end in join_spans(split_long(_speech_spans(samples), samples, seconds), seconds, len(samples) / 16000):
                found, _ = self._model.transcribe(
                    samples[int(start * 16000):int(end * 16000)], language=spoken, task="translate", beam_size=self.beam_size,
                    vad_filter=False, condition_on_previous_text=False, without_timestamps=True,
                    max_new_tokens=int((end - start) * MAX_TOKENS_PER_SECOND) + 10)
                first = next(iter(found), None)  # later windows are silence, see _in_pieces
                if first and first.compression_ratio <= LOOP_COMPRESSION_RATIO:
                    out.append(first.text.strip())
            # A comma keeps the sentences of two pieces apart without cutting "BP is, 160 by 95"
            return " ".join(x if x[-1] in ".,?!" or x is out[-1] else f"{x}," for x in out if x).strip() or None
        except Exception:
            log.warning("The second listen failed; using the transcript alone", exc_info=True)
            return None

    def _in_pieces(self, model: Any, samples: Any, speech: list[tuple[float, float]], language: str, word_timestamps: bool) -> list[Segment]:
        segments: list[Segment] = []
        for start, end in join_spans(split_long(speech, samples, self.piece_seconds), self.piece_seconds, len(samples) / 16000):
            found, _ = model.transcribe(
                samples[int(start * 16000):int(end * 16000)], language=language, beam_size=self.beam_size, vad_filter=False,
                word_timestamps=word_timestamps, condition_on_previous_text=False,
                # Models tuned for one language were trained without time marks; asked for them, the Tamil one
                # added filler such as "சரியல்ல. ஆஹ்" after every piece. Word times do not need them.
                without_timestamps=True,
                max_new_tokens=int((end - start) * MAX_TOKENS_PER_SECOND) + 10,
            )
            window = None
            for s in found:
                # A piece fits in Whisper's first window. After it Whisper tries again on the silence that is
                # left and invents words there ("நான் செய்துவிட்டேன்"), so stop: this also saves the time.
                window = getattr(s, "seek", 0) if window is None else window
                if getattr(s, "seek", 0) != window:
                    break
                segments.append(self._segment(s, start))
        return segments

    @staticmethod
    def _segment(s: Any, offset: float = 0.0) -> Segment:
        return Segment(
            start=round(s.start + offset, 2), end=round(s.end + offset, 2), text=s.text.strip(),
            avg_logprob=round(float(s.avg_logprob), 3), no_speech_prob=round(float(s.no_speech_prob), 3),
            compression_ratio=round(float(s.compression_ratio), 2),
            words=[Word(text=w.word.strip(), start=round(float(w.start) + offset, 2), end=round(float(w.end) + offset, 2),
                        probability=round(float(w.probability), 3)) for w in (s.words or [])],
        )


_service: Optional[ASRService] = None
_service_key: Optional[tuple] = None


def get_asr_service() -> ASRService:
    """The shared instance, so each model is loaded only once."""
    global _service, _service_key
    s = get_settings()
    key = (s.local_whisper_model, s.local_whisper_model_hi, s.local_whisper_model_ta, s.local_whisper_piece_seconds,
           s.local_whisper_device, s.local_whisper_device_hi_ta)
    if _service is None or _service_key != key:
        _service, _service_key = ASRService(), key
    return _service
