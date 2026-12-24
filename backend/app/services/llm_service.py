"""Transcript -> structured handover, using a model that Ollama runs on this computer.

The model only copies out what was said. app/utils/fact_check.py then compares every number with the
transcript, so an invented, corrected or conflicting value is flagged and never passed on silently.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import time
from typing import Any, Optional
from urllib.parse import urlsplit

import httpx

from app.config import get_settings
from app.schemas.handover import MODEL_OUTPUT_SCHEMA, ExtractionResult, FieldStatus
from app.utils.fact_check import check_extraction
from app.utils.second_listen import compare_listens
from app.utils.number_words import convert_numbers

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2
MAX_TRANSCRIPT_CHARS = 8000
CONTEXT_TOKENS = 4096
MAX_OUTPUT_TOKENS = 700
# Container names used by docker-compose.local-ai.yml: still this computer
_LOCAL_NAMES = {"localhost", "ollama", "host.docker.internal"}

# Letters, not real-looking numbers: Llama-sized models copy example values into their answers
SYSTEM_PROMPT = """You copy facts out of an ambulance handover transcript into JSON. The transcript may mix English, Hindi and Tamil.

Rules:
1. Copy only what the paramedic said. If something was not said, use null or an empty list. Never guess a value.
2. Never write 0 for something that was not said.
3. If the paramedic corrects a value ("sorry", "actually", "no"), use the corrected value.
4. If two different values are given and neither is corrected, use null and describe it in unclear_statements.
5. Do not diagnose. Keep words such as "possible" or "suspected". Do not name a disease that was not said.
6. symptom_onset: copy the words used, for example "about N minutes ago".
7. chief_complaint: the main problem, in short English words.
8. medical_history: only conditions the patient already had. Keep negatives ("not diabetic").
9. allergies: ["none"] only if the paramedic said there are no allergies. If allergies were not mentioned, use [].
10. interventions: only treatment that was already given. Include the dose if it was said.
11. blood_pressure: "systolic/diastolic". eta_minutes: minutes until they reach the hospital, not the time since symptoms began.
12. consciousness: the words used, for example "alert", "confused", "responds to voice".
13. Write every text value in English letters, in short English. Never answer in Hindi or Tamil script.
14. If part of the transcript makes no sense, leave those fields empty. Do not try to repair it."""


class LLMUnavailableError(RuntimeError):
    """Ollama is not running, or the model has not been downloaded."""


class LLMResponseError(RuntimeError):
    """The model answered, but not with usable JSON."""


class CloudModelError(ValueError):
    """The settings point away from this computer."""


def require_local(url: str, model: str) -> None:
    """Patient data must not leave this computer: refuse remote servers and Ollama's cloud models."""
    host = (urlsplit(url).hostname or "").lower()
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host in _LOCAL_NAMES
    if not local:
        raise CloudModelError(f"LOCAL_LLM_URL must point to this computer, not '{host or url}'.")
    if re.search(r"[:-]cloud$", model.strip().lower()):
        raise CloudModelError(f"'{model}' runs on Ollama's servers. Choose a model that runs on this computer.")


def _parse_json(raw: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise LLMResponseError(f"The model returned invalid JSON: {exc}") from exc
    if not isinstance(value, dict) or not set(value) & set(MODEL_OUTPUT_SCHEMA["properties"]):
        raise LLMResponseError("The model's JSON does not have the expected fields.")
    return value


class LLMService:
    def __init__(self, model: Optional[str] = None, url: Optional[str] = None, timeout: Optional[float] = None,
                 transport: Optional[httpx.BaseTransport] = None) -> None:
        s = get_settings()
        self.model = model or s.local_llm_model
        self.url = (url or s.local_llm_url).rstrip("/")
        self.timeout = timeout or s.local_llm_timeout_sec
        self.keep_alive = s.local_llm_keep_alive
        self._transport = transport  # tests only
        require_local(self.url, self.model)

    def _client(self, timeout: Optional[float] = None) -> httpx.Client:
        # trust_env=False: a system proxy must not carry patient data off this computer
        return httpx.Client(timeout=timeout or self.timeout, transport=self._transport, trust_env=False)

    def status(self) -> dict[str, Any]:
        """Is Ollama running, and is the model downloaded? Never raises."""
        try:
            with self._client(3.0) as client:
                names = [m.get("name", "") for m in client.get(f"{self.url}/api/tags").raise_for_status().json().get("models", [])]
        except Exception as exc:
            return {"available": False, "model": self.model, "detail": f"Ollama is not running ({type(exc).__name__})."}
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        if wanted not in names:
            return {"available": False, "model": self.model, "detail": f"Model not downloaded. Run: ollama pull {self.model}"}
        return {"available": True, "model": self.model, "detail": "ready"}

    def _chat(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": MODEL_OUTPUT_SCHEMA,
            "keep_alive": self.keep_alive,
            "options": {"temperature": 0, "seed": 7, "num_ctx": CONTEXT_TOKENS, "num_predict": MAX_OUTPUT_TOKENS},
        }
        try:
            with self._client() as client:
                resp = client.post(f"{self.url}/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise LLMUnavailableError(f"The local model did not answer within {self.timeout:.0f} s.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Cannot reach Ollama at {self.url}. Is it running? ({type(exc).__name__})") from exc
        if resp.status_code == 404:
            raise LLMUnavailableError(f"Model '{self.model}' is not downloaded. Run: ollama pull {self.model}")
        if resp.status_code >= 400:
            raise LLMUnavailableError(f"Ollama error {resp.status_code}: {resp.text[:200]}")
        try:
            payload = resp.json()
            payload["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMResponseError("Ollama sent an unexpected reply.") from exc
        return payload

    def extract(self, transcript: str, english: Optional[str] = None) -> ExtractionResult:
        """`english`: the second listen of a Hindi or Tamil recording. The model reads that one, because small models
        read Tamil badly, and the rules then compare it with the transcript."""
        original = transcript
        if not transcript.strip():
            raise ValueError("The transcript is empty.")
        if len(transcript) > MAX_TRANSCRIPT_CHARS:
            raise ValueError(f"The transcript is too long (over {MAX_TRANSCRIPT_CHARS} characters).")
        # The model sees digits ("ek sau chaudah" -> 114): small models read number words badly
        messages = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"Transcript:\n{convert_numbers(english or transcript)[0].strip()}"}]

        started = time.perf_counter()
        load_ns = prompt_tokens = output_tokens = 0
        error: Optional[LLMResponseError] = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                payload = self._chat(messages)
                load_ns += payload.get("load_duration") or 0
                prompt_tokens += payload.get("prompt_eval_count") or 0
                output_tokens += payload.get("eval_count") or 0
                raw = payload["message"]["content"]
                if payload.get("done_reason") == "length":
                    raise LLMResponseError("The model's answer was cut off.")
                parsed = _parse_json(raw)
            except LLMResponseError as exc:
                log.warning("Extraction attempt %d failed: %s", attempt, exc)
                error = exc
                continue
            llm_ms = int((time.perf_counter() - started) * 1000)
            checking = time.perf_counter()
            data, fields = compare_listens(parsed, original, english) if english else check_extraction(parsed, original)
            return ExtractionResult(
                transcript=original, data=data, fields=fields,
                needs_review=[n for n, r in fields.items() if r.status in (FieldStatus.UNCERTAIN, FieldStatus.CONFLICTING)],
                raw_output=raw, model=self.model, attempts=attempt,
                llm_ms=llm_ms, validation_ms=int((time.perf_counter() - checking) * 1000), model_load_ms=load_ns // 1_000_000,
                prompt_tokens=prompt_tokens, output_tokens=output_tokens,
            )
        raise LLMResponseError(f"No usable answer after {MAX_ATTEMPTS} attempts. Last problem: {error}")


def get_llm_service() -> LLMService:
    """Holds no model itself (Ollama does), so a new one follows any change in the settings."""
    return LLMService()
