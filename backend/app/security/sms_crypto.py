"""Protected 2G SMS packets (single SMS, <= 160 characters) with tamper detection.

Modes:
- "aes-256-gcm" (when the `cryptography` package is installed): confidentiality + integrity.
  The GH1 text is packed 6 bits per character, encrypted with AES-256-GCM (12-byte random nonce,
  16-byte tag, "GH1E" as associated data) and base64url-encoded:  GH1E|<nonce+ciphertext+tag>
- "hmac-sha256" (stdlib fallback): integrity only, the packet stays readable.
  GH1|...|M:<6 hex>  where the tag is the first 24 bits of HMAC-SHA256(key, packet).

Verification never drops an emergency: a packet that fails its check is returned with
quarantine=True and a warning to confirm by voice call.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re

from app.security.config import get_security_config

MAX_SMS = 160
PREFIX_ENC = "GH1E|"
TAG_RE = re.compile(r"^(?P<body>GH1\|.*)\|M:(?P<tag>[0-9a-fA-F]{6})$")
TAMPER_WARNING = "Unverified / Tampered SMS — Confirm by Voice Call"

# 64-symbol alphabet for 6-bit packing of GH1 packets (upper case, digits, packet punctuation)
_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ|/_?#.-:+,=%*()<>!@&;' $^~abcd"[:64]
_INDEX = {c: i for i, c in enumerate(_ALPHABET)}

try:  # optional dependency
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # type: ignore

    HAS_AESGCM = True
except Exception:  # pragma: no cover - depends on the environment
    AESGCM = None  # type: ignore
    HAS_AESGCM = False


def crypto_mode() -> str:
    return "aes-256-gcm" if HAS_AESGCM else "hmac-sha256"


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", text or ""):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _pack(plain: str) -> bytes:
    """1 length byte + 6 bits per character; byte 0x00 + UTF-8 when a character is outside the alphabet."""
    if 0 < len(plain) <= 255 and all(c in _INDEX for c in plain):
        bits = 0
        nbits = 0
        out = bytearray([len(plain)])
        for c in plain:
            bits = (bits << 6) | _INDEX[c]
            nbits += 6
            while nbits >= 8:
                nbits -= 8
                out.append((bits >> nbits) & 0xFF)
        if nbits:
            out.append((bits << (8 - nbits)) & 0xFF)
        return bytes(out)
    return b"\x00" + plain.encode("utf-8")


def _unpack(data: bytes) -> str:
    if not data:
        raise ValueError("empty")
    n = data[0]
    if n == 0:
        return data[1:].decode("utf-8")
    bits = 0
    nbits = 0
    chars: list[str] = []
    for byte in data[1:]:
        bits = (bits << 8) | byte
        nbits += 8
        while nbits >= 6 and len(chars) < n:
            nbits -= 6
            chars.append(_ALPHABET[(bits >> nbits) & 0x3F])
    if len(chars) != n:
        raise ValueError("truncated")
    return "".join(chars)


def _hmac_tag(body: str) -> str:
    key = get_security_config().sms_key
    return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()[:6]


def protect_sms_packet(plain_packet: str) -> dict:
    plain = (plain_packet or "").strip()
    if not plain.startswith("GH1|"):
        raise ValueError("Expected a plaintext GH1|... packet")
    if HAS_AESGCM:
        nonce = os.urandom(12)
        sealed = AESGCM(get_security_config().sms_key).encrypt(nonce, _pack(plain), b"GH1E")
        protected = PREFIX_ENC + _b64e(nonce + sealed)
        mode = "aes-256-gcm"
        encrypted = True
    else:
        protected = f"{plain}|M:{_hmac_tag(plain)}"
        mode = "hmac-sha256"
        encrypted = False
    return {
        "plain_packet": plain,
        "protected_packet": protected,
        "mode": mode,
        "encrypted": encrypted,
        "length": len(protected),
        "plain_length": len(plain),
        "fits_single_sms": len(protected) <= MAX_SMS,
    }


def verify_and_open_sms_packet(packet: str) -> dict:
    p = (packet or "").strip()
    if p.startswith(PREFIX_ENC):
        if not HAS_AESGCM:
            return _result("tampered_unverified", None, True,
                           "Encrypted packet but AES-GCM is unavailable on this server. " + TAMPER_WARNING, "aes-256-gcm")
        try:
            raw = _b64d(p[len(PREFIX_ENC):])
            if len(raw) < 12 + 16 + 1:
                raise ValueError("too short")
            plain = _unpack(AESGCM(get_security_config().sms_key).decrypt(raw[:12], raw[12:], b"GH1E"))
            return _result("verified", plain, False, None, "aes-256-gcm")
        except Exception:
            return _result("tampered_unverified", None, True, TAMPER_WARNING, "aes-256-gcm")
    m = TAG_RE.match(p)
    if m:
        body = m.group("body")
        if hmac.compare_digest(_hmac_tag(body), m.group("tag").lower()):
            return _result("verified", body, False, None, "hmac-sha256")
        # Readable but unverified: the ER still sees it, flagged, never silently dropped
        return _result("tampered_unverified", body, True, TAMPER_WARNING, "hmac-sha256")
    if p.startswith("GH1|"):
        return _result("plaintext_unverified", p, False,
                       "Legacy plaintext packet: content cannot be verified. Confirm by voice call when possible.",
                       "plaintext")
    return _result("tampered_unverified", None, True, TAMPER_WARNING, "unknown")


def _result(status: str, plain: str | None, quarantine: bool, warning: str | None, mode: str) -> dict:
    return {"status": status, "plain_packet": plain, "quarantine": quarantine, "warning": warning, "mode": mode}


def flip_one_byte(packet: str) -> str:
    """Demo helper: change exactly one character in the protected payload (not the prefix)."""
    if not packet:
        return packet
    start = len(PREFIX_ENC) if packet.startswith(PREFIX_ENC) else 4
    idx = start + (len(packet) - start) // 2
    ch = packet[idx]
    if ch.isdigit():
        repl = "7" if ch != "7" else "3"
    elif ch.isalpha():
        repl = "B" if ch != "B" else "C"
    else:
        repl = "_" if ch != "_" else "-"
    if not packet.startswith(PREFIX_ENC) and ch in "|/":
        idx = start  # keep the packet's structure; flip a data character instead
        repl = "X" if packet[idx] != "X" else "Y"
    return packet[:idx] + repl + packet[idx + 1:]
