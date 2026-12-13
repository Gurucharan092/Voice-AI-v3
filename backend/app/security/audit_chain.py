"""Tamper-evident SHA-256 audit chain (medico-legal), one chain per case, in its own SQLite file.

event_hash = sha256(f"{prev_hash}|{timestamp}|{actor_role}|{event_type}|{payload_summary}")
Genesis prev_hash = "0" * 64. Any edited, deleted or reordered block breaks verification.
payload_summary must never contain raw PHI: callers pass redacted summaries.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import threading
from datetime import datetime, timezone
from typing import Optional

from app.security.config import get_security_config

GENESIS = "0" * 64
_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None
_conn_path: Optional[str] = None


def _connect() -> sqlite3.Connection:
    global _conn, _conn_path
    path = get_security_config().audit_db_path
    if _conn is None or _conn_path != path:
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        _conn = sqlite3.connect(path, check_same_thread=False)
        _conn_path = path
        _conn.execute(
            """CREATE TABLE IF NOT EXISTS audit_blocks (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   case_id TEXT NOT NULL,
                   seq INTEGER NOT NULL,
                   timestamp TEXT NOT NULL,
                   actor_role TEXT NOT NULL,
                   event_type TEXT NOT NULL,
                   payload_summary TEXT NOT NULL,
                   prev_hash TEXT NOT NULL,
                   event_hash TEXT NOT NULL,
                   UNIQUE (case_id, seq)
               )"""
        )
        _conn.execute("CREATE INDEX IF NOT EXISTS ix_audit_blocks_case ON audit_blocks (case_id, seq)")
        _conn.commit()
    return _conn


def reset_connection() -> None:
    """Tests: drop the cached connection so a new AUDIT_DB_PATH takes effect."""
    global _conn, _conn_path
    with _lock:
        if _conn is not None:
            _conn.close()
        _conn = None
        _conn_path = None


def compute_hash(prev_hash: str, timestamp: str, actor_role: str, event_type: str, payload_summary: str) -> str:
    return hashlib.sha256(
        f"{prev_hash}|{timestamp}|{actor_role}|{event_type}|{payload_summary}".encode("utf-8")
    ).hexdigest()


def append_event(case_id: str, actor_role: str, event_type: str, payload_summary: str) -> dict:
    case_id = (case_id or "unassigned")[:64]
    actor_role = (actor_role or "unknown")[:32]
    event_type = (event_type or "event")[:64]
    payload_summary = (payload_summary or "")[:500]
    with _lock:
        conn = _connect()
        row = conn.execute(
            "SELECT seq, event_hash FROM audit_blocks WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (case_id,)
        ).fetchone()
        seq = (row[0] + 1) if row else 1
        prev_hash = row[1] if row else GENESIS
        timestamp = datetime.now(timezone.utc).isoformat()
        event_hash = compute_hash(prev_hash, timestamp, actor_role, event_type, payload_summary)
        conn.execute(
            "INSERT INTO audit_blocks (case_id, seq, timestamp, actor_role, event_type, payload_summary, prev_hash, event_hash)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (case_id, seq, timestamp, actor_role, event_type, payload_summary, prev_hash, event_hash),
        )
        conn.commit()
    return {
        "case_id": case_id, "seq": seq, "timestamp": timestamp, "actor_role": actor_role,
        "event_type": event_type, "payload_summary": payload_summary, "prev_hash": prev_hash, "event_hash": event_hash,
    }


def _blocks(case_id: str) -> list[dict]:
    with _lock:
        rows = _connect().execute(
            "SELECT seq, timestamp, actor_role, event_type, payload_summary, prev_hash, event_hash"
            " FROM audit_blocks WHERE case_id = ? ORDER BY seq",
            (case_id,),
        ).fetchall()
    keys = ("seq", "timestamp", "actor_role", "event_type", "payload_summary", "prev_hash", "event_hash")
    return [dict(zip(keys, r)) for r in rows]


def verify_chain(case_id: str) -> dict:
    blocks = _blocks(case_id)
    expected_prev = GENESIS
    broken_at: Optional[int] = None
    for i, b in enumerate(blocks, start=1):
        recomputed = compute_hash(b["prev_hash"], b["timestamp"], b["actor_role"], b["event_type"], b["payload_summary"])
        ok = b["seq"] == i and b["prev_hash"] == expected_prev and recomputed == b["event_hash"]
        b["valid"] = ok and broken_at is None
        if not ok and broken_at is None:
            broken_at = b["seq"]
        expected_prev = b["event_hash"]
    return {
        "case_id": case_id,
        "intact": broken_at is None,
        "total_blocks": len(blocks),
        "broken_at_seq": broken_at,
        "latest_hash": blocks[-1]["event_hash"] if blocks else GENESIS,
        "blocks": blocks,
    }


def chain_overview() -> dict:
    """All chains: how many, total blocks, and which (if any) fail verification."""
    with _lock:
        case_ids = [r[0] for r in _connect().execute("SELECT DISTINCT case_id FROM audit_blocks").fetchall()]
    broken = []
    total = 0
    for cid in case_ids:
        v = verify_chain(cid)
        total += v["total_blocks"]
        if not v["intact"]:
            broken.append({"case_id": cid, "broken_at_seq": v["broken_at_seq"]})
    return {"chains": len(case_ids), "total_blocks": total, "broken": broken, "intact": not broken}
