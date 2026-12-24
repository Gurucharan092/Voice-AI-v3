"""In-memory ring buffer of recent security events (last 50) + running counters, for live UI toasts."""

from __future__ import annotations

import itertools
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Optional

_lock = threading.Lock()
_events: deque[dict] = deque(maxlen=50)
_ids = itertools.count(1)
counters = {
    "requests_inspected": 0,
    "phi_redactions": 0,
    "injections_flagged": 0,
    "audit_blocks": 0,
    "sms_verified": 0,
    "sms_quarantined": 0,
}


def record(kind: str, title: str, detail: str = "", severity: str = "info",
           case_id: Optional[str] = None, path: Optional[str] = None) -> dict:
    event = {
        "id": next(_ids),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "title": title,
        "detail": detail[:300],
        "severity": severity,
        "case_id": case_id,
        "path": path,
    }
    with _lock:
        _events.append(event)
    return event


def bump(name: str, by: int = 1) -> None:
    with _lock:
        counters[name] = counters.get(name, 0) + by


def recent(since_id: int = 0, limit: int = 50) -> list[dict]:
    with _lock:
        items = [e for e in _events if e["id"] > since_id]
    return items[-limit:]


def snapshot_counters() -> dict:
    with _lock:
        return dict(counters)


def reset() -> None:
    """Tests only."""
    with _lock:
        _events.clear()
        for k in counters:
            counters[k] = 0
