// Typed helpers for the GoldenHour Shield security API (/api/security/*). Self-contained: uses the
// app's API base URL and sign-in token, nothing else from the core app.
import { apiUrl } from '../../lib/api';
import { getAccessToken } from '../../lib/supabase';

export interface SecurityLayer {
  id: 'tls' | 'auth' | 'phi' | 'guard' | 'core' | 'audit';
  name: string;
  ok: boolean;
  detail: string;
}

export interface SecurityCounters {
  requests_inspected: number;
  phi_redactions: number;
  injections_flagged: number;
  audit_blocks: number;
  sms_verified: number;
  sms_quarantined: number;
}

export interface SecurityStatus {
  enabled: boolean;
  label: string;
  layers: SecurityLayer[];
  transport: { tls: boolean; protocol: string; edge: string; label: string };
  counters: SecurityCounters;
  audit: { chains: number; total_blocks: number; broken: { case_id: string; broken_at_seq: number }[]; intact: boolean };
  audio_retention: {
    ttl_minutes: number;
    media_dir_exists: boolean;
    clips_total: number;
    clips_past_ttl: number;
    oldest_clip_minutes: number | null;
    enforcement: string;
    compliant: boolean;
  };
  sovereign_ai: { local_llm: boolean; local_asr: boolean; cloud_ai_configured: boolean; zero_key_mode: boolean };
  sms: { mode: string; key_ephemeral: boolean };
  enforce_phi_redaction: boolean;
  viewer_role: string | null;
}

export interface SecurityEvent {
  id: number;
  timestamp: string;
  kind: 'prompt_injection' | 'phi_redacted' | 'audit_block' | 'sms_tampered' | 'sms_verified' | string;
  title: string;
  detail: string;
  severity: 'info' | 'warning' | 'critical' | string;
  case_id: string | null;
  path: string | null;
}

export interface SecurityEventsResponse {
  events: SecurityEvent[];
  last_id: number;
  counters: SecurityCounters;
}

export interface RedactionResult {
  redacted_text: string;
  redactions_count: number;
  redacted_types: string[];
  before_after_preview: { before: string; after: string };
}

export interface InjectionResult {
  flagged: boolean;
  matched_patterns: { category: string; risk: string; phrase: string }[];
  risk_level: 'none' | 'low' | 'medium' | 'high';
  mitigation: string;
}

export interface RedactAndGuardResponse {
  input: string;
  redaction: RedactionResult;
  injection: InjectionResult;
}

export interface SmsProtectResponse {
  plain_packet: string;
  protected_packet: string;
  mode: string;
  encrypted: boolean;
  length: number;
  plain_length: number;
  fits_single_sms: boolean;
}

export interface SmsVerifyResponse {
  packet: string;
  tampered_input: boolean;
  status: 'verified' | 'tampered_unverified' | 'plaintext_unverified';
  plain_packet: string | null;
  quarantine: boolean;
  warning: string | null;
  mode: string;
}

export interface AuditBlock {
  seq: number;
  timestamp: string;
  actor_role: string;
  event_type: string;
  payload_summary: string;
  prev_hash: string;
  event_hash: string;
  valid: boolean;
}

export interface AuditVerifyResponse {
  case_id: string;
  intact: boolean;
  total_blocks: number;
  broken_at_seq: number | null;
  latest_hash: string;
  blocks: AuditBlock[];
}

async function securityFetch<T>(path: string, init: RequestInit = {}, timeoutMs = 6000): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const headers = new Headers(init.headers);
    const token = await getAccessToken();
    if (token) headers.set('Authorization', `Bearer ${token}`);
    if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
    const resp = await fetch(apiUrl(path), { ...init, headers, signal: controller.signal });
    const text = await resp.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    if (!resp.ok) {
      const detail = (data as { detail?: string } | null)?.detail;
      throw new Error(detail || `HTTP ${resp.status}`);
    }
    return data as T;
  } finally {
    window.clearTimeout(timer);
  }
}

export const securityApi = {
  status: () => securityFetch<SecurityStatus>('/api/security/status'),
  events: (since: number) => securityFetch<SecurityEventsResponse>(`/api/security/events?since=${since}`),
  redactAndGuard: (text?: string) =>
    securityFetch<RedactAndGuardResponse>('/api/security/demo/redact-and-guard', {
      method: 'POST',
      body: JSON.stringify({ text: text?.trim() || null }),
    }),
  smsProtect: (packet?: string) =>
    securityFetch<SmsProtectResponse>('/api/security/demo/sms-protect', {
      method: 'POST',
      body: JSON.stringify({ packet: packet?.trim() || null }),
    }),
  smsVerify: (packet: string, tamper = false) =>
    securityFetch<SmsVerifyResponse>('/api/security/demo/sms-verify', {
      method: 'POST',
      body: JSON.stringify({ packet, tamper }),
    }),
  verifyAudit: (caseId: string) =>
    securityFetch<AuditVerifyResponse>(`/api/security/audit/${encodeURIComponent(caseId)}/verify`),
};
