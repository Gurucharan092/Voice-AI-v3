"""SecurityLayerMiddleware: pure ASGI, fail-open, WebSockets untouched.

Stage 1  Transport & headers: TLS detection (X-Forwarded-Proto), bearer-token presence telemetry
         (read-only, never blocks; demo tokens keep working), hardening response headers.
Stage 2  Payload inspection on JSON transcript routes: PHI redaction + prompt-injection check, live
         event, SHA-256 audit block. Non-destructive by default (the app receives the original body);
         SECURITY_ENFORCE_PHI_REDACTION=true forwards the masked transcript instead. Multipart audio
         routes: metadata only; the upload stream is passed through unread.
Stage 3  Response telemetry headers: X-PHI-Redacted, X-Prompt-Guard, X-Audit-Hash.

/api/security/* is served here (sign-in checked with the app's own authenticator, any portal),
because the core auth middleware reserves unknown /api paths for the EMT portal.
Any exception inside the layer falls back to passing the request through unchanged.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Awaitable, Callable, Optional

from app.security import audit_chain, events
from app.security.audio_ttl import transport_status
from app.security.config import get_security_config
from app.security.phi_redactor import redact_phi
from app.security.prompt_guard import inspect_prompt_injection

log = logging.getLogger("goldenhour.security")

HARDENING_HEADERS = [
    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-security-layer", b"GoldenHour-Shield-v1"),
]
MAX_INSPECT_BYTES = 64 * 1024

# (method, regex, case-id group, kind)
_JSON_ROUTES = [
    ("POST", re.compile(r"^/api/handover/text$"), None, "handover.text"),
    ("POST", re.compile(r"^/api/cases/(?P<cid>[^/]+)/messages/text$"), "cid", "conversation.text"),
    ("POST", re.compile(r"^/api/cases/(?P<cid>[^/]+)/reconcile$"), "cid", "handover.reconcile"),
]
_AUDIO_ROUTES = [
    ("POST", re.compile(r"^/api/handover$"), None, "handover.audio"),
    ("POST", re.compile(r"^/api/cases/(?P<cid>[^/]+)/messages/voice$"), "cid", "conversation.voice"),
    ("POST", re.compile(r"^/api/handover/(?P<cid>[^/]+)/(answer|confirm)$"), "cid", "handover.followup"),
    ("POST", re.compile(r"^/api/handover/(?P<cid>[^/]+)/update$"), "cid", "handover.update"),
]
_TEXT_FIELDS = ("transcript", "text")
_CASE_ID_RE = re.compile(r'"id"\s*:\s*"(GH-[A-Z0-9]{4,12})"')

Authenticate = Callable[[str], Awaitable[str]]


def _match(routes, method: str, path: str):
    for m, rx, group, kind in routes:
        if m == method:
            hit = rx.match(path)
            if hit:
                return (hit.group(group) if group else None), kind
    return None


def _headers(scope) -> dict[str, str]:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}


def _token_kind(headers: dict[str, str]) -> str:
    scheme, _, token = headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        return "none"
    if token.startswith("demo-"):
        return "demo"
    return "jwt" if token.count(".") == 2 else "opaque"


class SecurityLayerMiddleware:
    def __init__(self, app, security_app=None, authenticate: Optional[Authenticate] = None) -> None:
        self.app = app
        self.security_app = security_app
        self.authenticate = authenticate

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)  # WebSockets / lifespan: untouched
        path = scope.get("path", "")
        if self.security_app is not None and path.startswith("/api/security"):
            return await self._serve_security_api(scope, receive, send)
        try:
            plan = self._plan(scope)
        except Exception:
            log.exception("security layer: planning failed; passing request through")
            plan = None
        if plan is None:
            return await self.app(scope, receive, send)
        try:
            receive = await plan.prepare(receive)
        except Exception:
            log.exception("security layer: inspection failed; passing request through")
            # prepare() only fails before consuming the body, or after buffering it into plan.replay
            receive = plan.replay_receive(receive) if plan.body_buffered else receive
            plan.disable_telemetry()
        return await self.app(scope, receive, plan.wrap_send(send))

    # ------------------------------------------------------------------------------------------
    def _plan(self, scope) -> "_RequestPlan":
        headers = _headers(scope)
        method = scope.get("method", "GET")
        path = scope.get("path", "")
        transport = transport_status(headers, scope.get("scheme", "http"))
        plan = _RequestPlan(scope, headers, transport)
        json_hit = _match(_JSON_ROUTES, method, path)
        audio_hit = None if json_hit else _match(_AUDIO_ROUTES, method, path)
        if json_hit:
            plan.mode = "json"
            plan.case_id, plan.kind = json_hit
        elif audio_hit:
            plan.mode = "audio"
            plan.case_id, plan.kind = audio_hit
        return plan

    async def _serve_security_api(self, scope, receive, send):
        method = scope.get("method", "GET")
        if method != "OPTIONS":
            headers = _headers(scope)
            scheme, _, token = headers.get("authorization", "").partition(" ")
            role = None
            if scheme.lower() == "bearer" and token.strip() and self.authenticate is not None:
                try:
                    role = await self.authenticate(token.strip())
                except Exception as exc:
                    status = getattr(exc, "status_code", 401)
                    return await _json(send, status, {"detail": getattr(exc, "detail", "Sign-in required")})
            if role is None:
                return await _json(send, 401, {"detail": "Sign-in required"})
            scope.setdefault("state", {})["portal_role"] = role
        await self.security_app(scope, receive, _add_headers(send, HARDENING_HEADERS))


class _RequestPlan:
    def __init__(self, scope, headers: dict[str, str], transport: dict) -> None:
        self.scope = scope
        self.headers = headers
        self.transport = transport
        self.mode: Optional[str] = None
        self.kind = ""
        self.case_id: Optional[str] = None
        self.body_buffered = False
        self.replay: list[dict] = []
        self.telemetry: list[tuple[bytes, bytes]] = []
        self.pending_audit: Optional[dict] = None  # handover.text: appended once the case id is known
        self.telemetry_enabled = True

    def disable_telemetry(self) -> None:
        self.telemetry = []
        self.pending_audit = None
        self.telemetry_enabled = False

    def replay_receive(self, receive):
        queue = list(self.replay)

        async def _receive():
            if queue:
                return queue.pop(0)
            return await receive()

        return _receive

    async def prepare(self, receive):
        if self.mode == "json":
            return await self._inspect_json(receive)
        if self.mode == "audio":
            self._audit_audio()
        return receive

    async def _inspect_json(self, receive):
        length = int(self.headers.get("content-length") or 0)
        ctype = self.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if length > MAX_INSPECT_BYTES or ctype != "application/json":
            return receive  # only JSON bodies are read; anything else streams through untouched
        chunks: list[bytes] = []
        more = True
        while more:
            message = await receive()
            self.replay.append(message)
            self.body_buffered = True
            if message["type"] != "http.request":
                break
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        body = b"".join(chunks)
        try:
            data: Any = json.loads(body or b"{}")
        except ValueError:
            return self.replay_receive(receive)
        field = next((f for f in _TEXT_FIELDS if isinstance(data, dict) and isinstance(data.get(f), str)), None)
        if field is None:
            return self.replay_receive(receive)

        cfg = get_security_config()
        text = data[field]
        redaction = redact_phi(text)
        injection = inspect_prompt_injection(text)
        role = _role_hint(self.headers)

        if cfg.enforce_phi_redaction and redaction.redactions_count:
            data[field] = redaction.redacted_text
            new_body = json.dumps(data).encode("utf-8")
            self.replay = [{"type": "http.request", "body": new_body, "more_body": False}]
            self.scope["headers"] = [
                (k, str(len(new_body)).encode()) if k.lower() == b"content-length" else (k, v)
                for k, v in self.scope.get("headers", [])
            ]

        summary = _summary(self.kind, redaction, injection, redaction.redacted_text, cfg.enforce_phi_redaction)
        self._telemetry_headers(redaction, injection)
        # Committed only after the core app accepts the request (see wrap_send)
        self.pending_audit = {"role": role, "summary": summary, "redaction": redaction, "injection": injection}
        return self.replay_receive(receive)

    def _audit_audio(self) -> None:
        role = _role_hint(self.headers)
        ctype = self.headers.get("content-type", "").split(";")[0]
        size = self.headers.get("content-length", "?")
        summary = f"{self.kind} upload metadata: type={ctype or '?'} bytes={size} tls={self.transport['tls']} (stream not read)"
        self.pending_audit = {"role": role, "summary": summary, "redaction": None, "injection": None}

    def _telemetry_headers(self, redaction, injection) -> None:
        phi = f"{redaction.redactions_count}" + (f"; types={','.join(redaction.redacted_types)}" if redaction.redacted_types else "")
        guard = f"flagged; risk={injection.risk_level}" if injection.flagged else "clean"
        self.telemetry += [(b"x-phi-redacted", phi.encode()), (b"x-prompt-guard", guard.encode())]

    def _commit(self, case_id: str, status: int) -> None:
        """Write the audit block for a request the core app accepted. Rejected requests (401 / 403 /
        404 / 422 ...) never touch a case's chain, so nobody can write to it without access."""
        p = self.pending_audit
        self.pending_audit = None
        if p is None or status >= 400 or not case_id:
            return
        redaction, injection = p["redaction"], p["injection"]
        events.bump("requests_inspected")
        if redaction is not None and redaction.redactions_count:
            events.bump("phi_redactions", redaction.redactions_count)
        if injection is not None and injection.flagged:
            events.bump("injections_flagged")
        block = audit_chain.append_event(case_id, p["role"], self.kind, p["summary"])
        self._after_audit(block, redaction, injection)

    def _after_audit(self, block: dict, redaction, injection) -> None:
        events.bump("audit_blocks")
        if self.telemetry_enabled:
            self.telemetry.append((b"x-audit-hash", block["event_hash"].encode()))
        _emit_request_event(block, redaction, injection, self.scope.get("path"))

    def wrap_send(self, send):
        hardening = HARDENING_HEADERS
        plan = self
        if plan.pending_audit is None:
            return _add_headers(send, lambda: hardening + plan.telemetry)

        if plan.case_id:
            # Case id is in the path: commit when the response starts, once the status is known
            async def _send_known(message):
                if message["type"] == "http.response.start":
                    try:
                        plan._commit(plan.case_id, message.get("status", 500))
                    except Exception:
                        log.exception("security layer: audit commit failed")
                    await _add_headers(send, lambda: hardening + plan.telemetry)(message)
                    return
                await send(message)

            return _send_known

        # handover.text / handover.audio create a case: hold the response until its body names the case
        held: dict = {"start": None, "body": []}

        async def _send(message):
            try:
                if message["type"] == "http.response.start":
                    held["start"] = message
                    return
                if message["type"] == "http.response.body":
                    held["body"].append(message.get("body", b""))
                    if message.get("more_body", False):
                        return
                    body = b"".join(held["body"])
                    start = held["start"]
                    try:
                        status = start.get("status", 500) if start else 500
                        m = _CASE_ID_RE.search(body[:4096].decode("utf-8", "ignore"))
                        if m:
                            plan._commit(m.group(1), status)
                    except Exception:
                        log.exception("security layer: deferred audit failed")
                    if start is not None:
                        await _add_headers(send, lambda: hardening + plan.telemetry)(start)
                    await send({"type": "http.response.body", "body": body, "more_body": False})
                    return
            except Exception:
                log.exception("security layer: response wrapper failed")
                raise
            await send(message)

        return _send


def _add_headers(send, extra):
    async def _send(message):
        if message["type"] == "http.response.start":
            try:
                pairs = extra() if callable(extra) else extra
                existing = {k.lower() for k, _ in message.get("headers", [])}
                message = dict(message)
                message["headers"] = list(message.get("headers", [])) + [
                    (k, v) for k, v in pairs if k not in existing
                ]
            except Exception:
                log.exception("security layer: header injection failed")
        await send(message)

    return _send


async def _json(send, status: int, payload: dict) -> None:
    body = json.dumps(payload).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
                + HARDENING_HEADERS})
    await send({"type": "http.response.body", "body": body})


def _role_hint(headers: dict[str, str]) -> str:
    """Actor label for the audit chain. Telemetry only: authorization stays with the core middleware."""
    kind = _token_kind(headers)
    if kind == "demo":
        token = headers.get("authorization", "").partition(" ")[2].strip()
        return token.removeprefix("demo-")[:16] or "demo"
    return {"jwt": "signed-in", "opaque": "signed-in", "none": "anonymous"}[kind]


def _summary(kind, redaction, injection, redacted_text: str, enforced: bool) -> str:
    phi = (f"PHI masked x{redaction.redactions_count} ({','.join(redaction.redacted_types)})"
           if redaction.redactions_count else "no PHI")
    guard = f"injection flagged ({injection.risk_level})" if injection.flagged else "no injection"
    mode = "enforced" if enforced else "inspect-only"
    snippet = redacted_text.replace("\n", " ")[:160]
    return f"{kind}: {phi}; {guard}; {mode}; text=\"{snippet}\""


def _emit_request_event(block: dict, redaction, injection, path) -> None:
    cfg = get_security_config()
    cid = block["case_id"]
    if injection is not None and injection.flagged:
        cats = sorted({m["category"].replace("_", " ") for m in injection.matched_patterns})
        events.record("prompt_injection", "Prompt Injection Flagged & Neutralized",
                      f"{', '.join(cats)} ({injection.risk_level} risk). Deterministic NEWS2/ESI unaffected.",
                      "critical", cid, path)
    if redaction is not None and redaction.redactions_count:
        where = "masked before the AI pipeline" if cfg.enforce_phi_redaction else "masked in the audit log"
        events.record("phi_redacted", f"PHI Redacted: {', '.join(_pretty(t) for t in redaction.redacted_types)}",
                      f"{redaction.redactions_count} identifier(s) {where}.", "warning", cid, path)
    events.record("audit_block", "SHA-256 Audit Block Appended",
                  f"{block['event_type']} · seq {block['seq']} · {block['event_hash'][:12]}…", "info", cid, path)


def _pretty(kind: str) -> str:
    return {"phone": "phone number", "id": "ID number", "email": "email", "name": "name"}.get(kind, kind)
