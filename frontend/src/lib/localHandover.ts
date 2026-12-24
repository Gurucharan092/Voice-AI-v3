/** Client for the local pipeline: process -> review -> confirm -> send (backend/app/local_ai_api.py). */
import { apiUrl } from './api';
import { getAccessToken } from './supabase';

export type FieldStatus = 'extracted' | 'missing' | 'uncertain' | 'conflicting' | 'paramedic_confirmed';
export type FieldValue = string | number | string[] | null;

export interface FieldResult {
  value: FieldValue;
  status: FieldStatus;
  corrected_from: FieldValue[];
  alternatives: FieldValue[];
  /** false: the AI guessed these and nobody was heard saying them, so never offer them as one tap */
  alternatives_heard: boolean;
  reason: string | null;
}

export interface HandoverDraft {
  id: string;
  status: 'awaiting_confirmation' | 'confirmed';
  transcript: { text: string; english_text?: string | null; language: string; audio_duration_sec: number };
  fields: Record<string, FieldResult>;
  needs_review: string[];
  missing_fields: string[];
  notes: string[];
  warnings: string[];
  extraction_error: string | null;
  report: { confirmed: boolean; text: string };
  timings: { asr_ms: number; llm_ms: number; total_ms: number; slowest: string };
  case_id: string | null;
}

export interface LocalHealth {
  status: 'ok' | 'degraded';
  asr: { available: boolean; detail: string };
  llm: { available: boolean; detail: string; model: string };
}

/** A recording the cloud could not process, on its way from the main EMT screen to the review screen. */
export interface PassedRecording {
  audio: Blob;
  name: string;
  reason: string;
}
let passed: PassedRecording | null = null;
export const passRecording = (recording: PassedRecording) => { passed = recording; };
export const takePassedRecording = () => {
  const recording = passed;
  passed = null;
  return recording;
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = await getAccessToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);
  let resp: Response;
  try {
    resp = await fetch(apiUrl(path), { ...init, headers });
  } catch {
    throw new Error('Cannot reach the GoldenHour server. Is it running?');
  }
  if (!resp.ok) {
    let message = `The server answered with error ${resp.status}.`;
    try {
      const { detail } = (await resp.json()) as { detail?: string | { message?: string } };
      if (typeof detail === 'string') message = detail;
      else if (detail?.message) message = detail.message;
    } catch {
      // keep the general message
    }
    throw new Error(message);
  }
  return (await resp.json()) as T;
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const localHealth = () => request<LocalHealth>('/api/health');

export function processHandover(audio: Blob, fileName: string, language: string): Promise<HandoverDraft> {
  const form = new FormData();
  form.append('audio', audio, fileName);
  if (language) form.append('language', language);
  return request<HandoverDraft>('/api/handover/process', { method: 'POST', body: form });
}

export const confirmDraft = (id: string, decisions: Record<string, FieldValue>, warningsChecked: boolean) =>
  request<HandoverDraft>(`/api/drafts/${id}/confirm`, json({ decisions, warnings_checked: warningsChecked }));

export const sendDraft = (id: string) => request<{ id: string }>(`/api/drafts/${id}/send`, { method: 'POST' });
