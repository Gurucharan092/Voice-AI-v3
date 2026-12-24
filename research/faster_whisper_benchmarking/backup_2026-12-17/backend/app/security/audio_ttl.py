"""Transport / perimeter telemetry and the voice-clip retention (TTL) check.

The TTL check is read-only: it counts clips older than AUDIO_TTL_MINUTES under MEDIA_DIR and
never deletes anything (deletion would be a core retention decision, outside this layer).
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from app.security.config import get_security_config


def transport_status(headers: dict[str, str], scheme: str) -> dict:
    proto = (headers.get("x-forwarded-proto") or scheme or "http").split(",")[0].strip().lower()
    tls = proto in ("https", "wss")
    return {
        "tls": tls,
        "protocol": proto,
        "edge": "AWS edge / load balancer (X-Forwarded-Proto)" if headers.get("x-forwarded-proto") else "direct",
        "label": "TLS (HTTPS / WSS)" if tls else "Plain HTTP (local dev — terminate TLS at the AWS edge in production)",
    }


def sovereign_ai_status() -> dict:
    """Is speech / extraction able to run on local models (no patient audio leaving the deployment)?"""
    try:
        from app.config import get_settings
        from app.asr import local_asr_available

        settings = get_settings()
        local_llm = bool(settings.local_llm_configured)
        local_asr = bool(local_asr_available())
        cloud = bool(settings.groq_api_key or settings.gemini_api_key)
    except Exception:
        local_llm = local_asr = cloud = False
    return {
        "local_llm": local_llm,
        "local_asr": local_asr,
        "cloud_ai_configured": cloud,
        "zero_key_mode": not (local_llm or local_asr or cloud),
    }


def audio_retention_status() -> dict:
    cfg = get_security_config()
    ttl_sec = cfg.audio_ttl_minutes * 60
    try:
        from app.config import get_settings

        media_dir = Path(get_settings().media_dir).expanduser()
    except Exception:
        media_dir = Path(os.getenv("MEDIA_DIR", "./data/audio"))
    total = expired = 0
    oldest_min = None
    now = time.time()
    if media_dir.is_dir():
        for path in media_dir.rglob("*"):
            if not path.is_file():
                continue
            total += 1
            age = now - path.stat().st_mtime
            oldest_min = max(oldest_min or 0, int(age // 60))
            if age > ttl_sec:
                expired += 1
    return {
        "ttl_minutes": cfg.audio_ttl_minutes,
        "media_dir_exists": media_dir.is_dir(),
        "clips_total": total,
        "clips_past_ttl": expired,
        "oldest_clip_minutes": oldest_min,
        "enforcement": "report-only (non-destructive)",
        "compliant": expired == 0,
    }
