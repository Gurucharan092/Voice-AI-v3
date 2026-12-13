import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle, FileLock2, Lock, LockOpen, ShieldAlert, ShieldCheck, X } from 'lucide-react';
import SecurityInspectorDrawer from './SecurityInspectorDrawer';
import { securityApi } from './securityApi';
import type { SecurityEvent, SecurityStatus } from './securityApi';

const EVENT_POLL_MS = 4000;
const STATUS_POLL_MS = 15000;
const TOAST_MS = 4000;

interface Toast extends SecurityEvent {
  expiresAt: number;
}

const TOAST_STYLE: Record<string, string> = {
  critical: 'border-rose-500/70 bg-rose-950/95 text-rose-50',
  warning: 'border-amber-500/70 bg-amber-950/95 text-amber-50',
  info: 'border-emerald-500/60 bg-slate-900/95 text-emerald-50',
};

export interface SecurityLayerOverlayProps {
  portal: 'er' | 'emt';
  /** Case shown on screen; pre-fills the Audit Chain tab */
  caseId?: string | null;
}

/**
 * GoldenHour Shield status pill (bottom-left corner) with live security toasts. Purely additive:
 * it only reads /api/security/*, and hides itself if the security layer is switched off or unreachable.
 */
export default function SecurityLayerOverlay({ portal, caseId = null }: SecurityLayerOverlayProps) {
  const [status, setStatus] = useState<SecurityStatus | null>(null);
  const [available, setAvailable] = useState(true);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [open, setOpen] = useState(false);
  const lastIdRef = useRef<number | null>(null);

  const refreshStatus = useCallback(async () => {
    try {
      setStatus(await securityApi.status());
      setAvailable(true);
    } catch {
      setAvailable(false);
    }
  }, []);

  // Status: on mount, then every 15 s
  useEffect(() => {
    void refreshStatus();
    const t = window.setInterval(() => void refreshStatus(), STATUS_POLL_MS);
    return () => window.clearInterval(t);
  }, [refreshStatus]);

  // Events: every 4 s; only events newer than page load become toasts
  useEffect(() => {
    let stopped = false;
    const poll = async () => {
      try {
        const since = lastIdRef.current ?? 0;
        const res = await securityApi.events(since);
        if (stopped) return;
        if (lastIdRef.current === null) {
          lastIdRef.current = res.last_id;
          return;
        }
        lastIdRef.current = res.last_id;
        if (res.events.length) {
          const now = Date.now();
          // EMT phone: one toast at a time so the read-back and record controls stay visible
          const keep = portal === 'emt' ? 1 : 4;
          setToasts((prev) => [...prev, ...res.events.slice(-3).map((e) => ({ ...e, expiresAt: now + TOAST_MS }))].slice(-keep));
          setStatus((s) => (s ? { ...s, counters: res.counters } : s));
        }
      } catch {
        // Layer off or offline: the pill shows that; no toasts
      }
    };
    void poll();
    const t = window.setInterval(() => void poll(), EVENT_POLL_MS);
    return () => {
      stopped = true;
      window.clearInterval(t);
    };
  }, [portal]);

  // Expire toasts
  useEffect(() => {
    if (!toasts.length) return;
    const next = Math.min(...toasts.map((t) => t.expiresAt)) - Date.now();
    const timer = window.setTimeout(
      () => setToasts((prev) => prev.filter((t) => t.expiresAt > Date.now())),
      Math.max(50, next),
    );
    return () => window.clearTimeout(timer);
  }, [toasts]);

  if (!available && !status) return null; // layer disabled / not deployed: render nothing

  const browserTls = typeof window !== 'undefined' && window.location.protocol === 'https:';
  const tls = Boolean(status?.transport.tls || browserTls);
  const auditIntact = status ? status.audit.intact : true;
  const allOk = Boolean(status && status.layers.every((l) => l.ok || l.id === 'tls'));

  return (
    <>
      <div className="fixed bottom-3 left-3 z-[60] flex flex-col items-start gap-2 pointer-events-none max-w-[calc(100vw-1.5rem)]">
        {/* Toasts */}
        <ul className="flex flex-col gap-2 w-80 max-w-full" aria-live="polite" aria-label="Security notifications">
          {toasts.map((t) => (
            <li
              key={t.id}
              className={`flex items-start gap-2 rounded-xl border px-3 py-2 shadow-xl text-xs ${
                // EMT: taps pass through to the app underneath (never block a button in the ambulance)
                portal === 'emt' ? 'pointer-events-none opacity-95' : 'pointer-events-auto'
              } ${TOAST_STYLE[t.severity] || TOAST_STYLE.info}`}
            >
              {t.kind === 'prompt_injection' || t.kind === 'sms_tampered' ? (
                <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
              ) : t.kind === 'phi_redacted' ? (
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              ) : (
                <FileLock2 className="w-4 h-4 shrink-0 mt-0.5" />
              )}
              <div className="min-w-0 flex-1">
                <p className="font-bold leading-snug">{t.title}</p>
                {t.detail && portal === 'er' && <p className="opacity-80 leading-snug truncate">{t.detail}</p>}
                {t.case_id && portal === 'er' && <p className="opacity-60 text-[10px]">{t.case_id}</p>}
              </div>
              {portal === 'er' && (
              <button
                type="button"
                onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
                aria-label="Dismiss notification"
                className="p-0.5 rounded hover:bg-white/10"
              >
                <X className="w-3.5 h-3.5" />
              </button>
              )}
            </li>
          ))}
        </ul>

        {/* Status pill */}
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-haspopup="dialog"
          aria-label="Open security inspector"
          className={`pointer-events-auto flex items-center gap-2 rounded-full border px-3 py-1.5 text-[11px] font-bold shadow-lg backdrop-blur ${
            !available
              ? 'border-slate-600 bg-slate-900/90 text-slate-400'
              : allOk
                ? 'border-emerald-500/60 bg-slate-950/90 text-emerald-300 hover:bg-slate-900'
                : 'border-amber-500/60 bg-slate-950/90 text-amber-300 hover:bg-slate-900'
          }`}
        >
          {allOk ? <ShieldCheck className="w-4 h-4" /> : <ShieldAlert className="w-4 h-4" />}
          <span className={portal === 'emt' ? 'hidden sm:inline' : ''}>
            {available ? 'Security Layer Active' : 'Security Layer offline'}
          </span>
          {status && (
            <>
              <span className="h-3 w-px bg-slate-700" aria-hidden />
              <span title="Identifiers masked by the PHI redactor">PHI Masked {status.counters.phi_redactions}</span>
              <span className="h-3 w-px bg-slate-700" aria-hidden />
              <span className={auditIntact ? '' : 'text-rose-400'} title="SHA-256 audit chains">
                Audit {auditIntact ? 'Intact' : 'BROKEN'}
              </span>
              <span className="h-3 w-px bg-slate-700" aria-hidden />
              <span className={`inline-flex items-center gap-0.5 ${tls ? '' : 'text-amber-300'}`} title={status.transport.label}>
                {tls ? <Lock className="w-3 h-3" /> : <LockOpen className="w-3 h-3" />}
                {tls ? 'TLS/WSS' : 'HTTP (dev)'}
              </span>
            </>
          )}
        </button>
      </div>

      {open && (
        <SecurityInspectorDrawer
          status={status}
          caseId={caseId}
          onClose={() => setOpen(false)}
          onRefreshStatus={refreshStatus}
        />
      )}
    </>
  );
}
