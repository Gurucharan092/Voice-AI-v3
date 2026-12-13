"""Security layer configuration (environment variables, safe defaults).

ENABLE_SECURITY_LAYER            true   master switch; false = the layer is not installed at all
SECURITY_ENFORCE_PHI_REDACTION   false  true = JSON transcripts are masked BEFORE they reach the
                                        handover / LLM pipeline; false = inspect + audit only
SMS_CRYPTO_KEY                   unset  shared 2G SMS key (any string; hashed to 256 bits).
                                        Unset = an ephemeral per-process dev key (reported in status)
AUDIO_TTL_MINUTES                60     voice-clip retention policy that the TTL check reports against
AUDIT_DB_PATH                    security_audit.db   separate SQLite file for the SHA-256 audit chain
"""

from __future__ import annotations

import hashlib
import os
import secrets
from dataclasses import dataclass
from functools import lru_cache


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class SecurityConfig:
    enabled: bool
    enforce_phi_redaction: bool
    sms_key: bytes
    sms_key_ephemeral: bool
    audio_ttl_minutes: int
    audit_db_path: str


@lru_cache
def get_security_config() -> SecurityConfig:
    raw_key = os.getenv("SMS_CRYPTO_KEY", "").strip()
    ephemeral = not raw_key
    key_material = raw_key.encode("utf-8") if raw_key else secrets.token_bytes(32)
    return SecurityConfig(
        enabled=_env_bool("ENABLE_SECURITY_LAYER", True),
        enforce_phi_redaction=_env_bool("SECURITY_ENFORCE_PHI_REDACTION", False),
        # Any string becomes a 256-bit key; both ends must share the same SMS_CRYPTO_KEY
        sms_key=hashlib.sha256(b"goldenhour-sms-v1|" + key_material).digest(),
        sms_key_ephemeral=ephemeral,
        audio_ttl_minutes=max(1, _env_int("AUDIO_TTL_MINUTES", 60)),
        audit_db_path=os.getenv("AUDIT_DB_PATH", "").strip() or "security_audit.db",
    )
