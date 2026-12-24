"""Live health of the cloud AI keys, so the app can switch to the on-device fallback by itself.

A key can be set and still not work: revoked or mistyped (401/403), out of quota (429), or the
server has no internet. Health used to report only "key is set", so the EMT screen said "Cloud AI
Active" while every handover failed. This module keeps the last real result for each provider:

- every real Groq / Gemini call reports success or failure here (asr.py, extract.py);
- a cheap key check (list models, no tokens used) runs at startup and on /api/ai-status?probe=1.

The EMT phone reads the snapshot from /health and turns on device speech recognition and the
rules parser when cloud AI is down. Nothing here decides a clinical value.
"""

import asyncio
import time
from typing import Any, Optional

import httpx

from app.config import get_settings

PROVIDERS = ("groq", "gemini")


class CloudAIFailedError(RuntimeError):
    """Every cloud provider failed and this computer's own pipeline is ready to take the recording."""


# A failure older than this no longer marks the provider down (a quota resets, a network blip ends)
STALE_AFTER_SEC = 300.0
PROBE_TIMEOUT_SEC = 5.0

_state: dict[str, dict[str, Any]] = {}
_probe_lock = asyncio.Lock()
_last_probe_at: float = 0.0


def _key_for(provider: str) -> str:
    s = get_settings()
    if provider == "groq":
        key = s.groq_api_key.strip()
        return "" if key.startswith("gsk_your_") else key
    key = s.gemini_api_key.strip()
    return "" if key.startswith("AIza_your_") else key


def classify(status: Optional[int] = None, exc: Optional[BaseException] = None, message: str = "") -> str:
    """Turn an HTTP status / exception / error text into one state the UI can explain."""
    text = (message or (str(exc) if exc else "")).lower()
    if "not configured" in text:
        return "missing"
    if status is None:
        for code in (401, 403, 429):
            if f"http {code}" in text:
                status = code
                break
    if status in (401, 403):
        return "invalid_key"
    if status == 429 or "quota" in text or "rate limit" in text:
        return "quota"
    if exc is not None and isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return "unreachable"
    if any(w in text for w in ("timeout", "timed out", "connecterror", "name resolution", "network")):
        return "unreachable"
    if status is not None and status >= 500:
        return "provider_error"
    return "error"


def record_success(provider: str) -> None:
    _state[provider] = {"state": "ok", "reason": None, "at": time.time()}


# Failures that say the provider itself is unusable. A 400 for one bad clip, or a reply that was
# not valid JSON, says nothing about the key and must not switch the phone to fallback mode.
DOWN_STATES = ("invalid_key", "quota", "unreachable", "provider_error")


def record_failure(provider: str, exc: Optional[BaseException] = None, status: Optional[int] = None,
                   message: str = "") -> None:
    state = classify(status=status, exc=exc, message=message)
    if state not in DOWN_STATES:
        return
    reason = (message or (f"{type(exc).__name__}: {exc}" if exc else "")).strip()[:160]
    _state[provider] = {"state": state, "reason": reason or state, "at": time.time()}


def _provider_view(provider: str) -> dict[str, Any]:
    if not _key_for(provider):
        return {"state": "missing", "reason": f"{provider.upper()}_API_KEY is not set", "checked_at": None}
    entry = _state.get(provider)
    if not entry:
        return {"state": "unknown", "reason": None, "checked_at": None}
    if entry["state"] != "ok" and time.time() - entry["at"] > STALE_AFTER_SEC:
        return {"state": "unknown", "reason": f"last failure was {entry['state']}", "checked_at": entry["at"]}
    return {"state": entry["state"], "reason": entry["reason"], "checked_at": entry["at"]}


def is_down(provider: str) -> bool:
    """True while a recent failure says the provider is unusable (key rejected, quota, no route).
    Callers skip it and go straight to their fallback instead of waiting for another timeout; after
    STALE_AFTER_SEC it is tried again, so a renewed quota or restored network is picked up."""
    return _provider_view(provider)["state"] in DOWN_STATES


def snapshot() -> dict[str, Any]:
    """{"groq": {...}, "gemini": {...}, "cloud_ok": bool, "mode": "cloud" | "fallback"}.
    cloud_ok is True when at least one provider works or has not been seen to fail."""
    providers = {p: _provider_view(p) for p in PROVIDERS}
    cloud_ok = any(v["state"] in ("ok", "unknown") for v in providers.values())
    return {**providers, "cloud_ok": cloud_ok, "mode": "cloud" if cloud_ok else "fallback"}


async def _probe_groq(client: httpx.AsyncClient, key: str) -> None:
    resp = await client.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"})
    if resp.status_code < 400:
        record_success("groq")
    else:
        record_failure("groq", status=resp.status_code, message=f"Groq key check HTTP {resp.status_code}")


async def _probe_gemini(client: httpx.AsyncClient, key: str) -> None:
    resp = await client.get(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", headers={"x-goog-api-key": key}
    )
    if resp.status_code < 400:
        record_success("gemini")
    else:
        # Gemini answers 400 API_KEY_INVALID for a bad key
        status = 401 if resp.status_code == 400 and "api_key" in resp.text.lower() else resp.status_code
        record_failure("gemini", status=status, message=f"Gemini key check HTTP {resp.status_code}")


async def probe_keys(force: bool = False) -> dict[str, Any]:
    """Check each configured key with a free 'list models' call. At most once a minute unless forced."""
    global _last_probe_at
    async with _probe_lock:
        if not force and time.time() - _last_probe_at < 60:
            return snapshot()
        _last_probe_at = time.time()
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_SEC) as client:
            jobs = []
            for provider, fn in (("groq", _probe_groq), ("gemini", _probe_gemini)):
                key = _key_for(provider)
                if key:
                    jobs.append((provider, fn(client, key)))
            results = await asyncio.gather(*(job for _, job in jobs), return_exceptions=True)
            for (provider, _), result in zip(jobs, results):
                if isinstance(result, BaseException):
                    record_failure(provider, exc=result)
    return snapshot()


def reset() -> None:
    """Tests only."""
    global _last_probe_at
    _state.clear()
    _last_probe_at = 0.0
