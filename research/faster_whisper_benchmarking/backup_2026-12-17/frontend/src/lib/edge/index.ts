/**
 * On-device fallback: the whole handover path on the phone, for when the AI keys do not work or
 * there is no data. Speech is recognised by the phone, the rules parser reads the numbers, NEWS2 /
 * ESI are computed the same way as on the server, and the paramedic confirms a read-back before the
 * 2G packet goes out. Every piece is a copy of the backend's deterministic path, checked by
 * `npm run test:edge` against shared/edge_vectors.json.
 */
import type { ATMIST, CasePayload, ExtractionFlag, Readback, ReadbackItem } from '../../types/handover';
import { encodeSmsPacket } from '../sms';
import { extractOnDevice } from './extract';
import { computeEsi, computeNews2 } from './score';

export { extractOnDevice } from './extract';
export { computeEsi, computeNews2 } from './score';
export { normalizeTranscript } from './normalize';

const READBACK_ITEMS: [string, string][] = [
  ['patient', 'Patient'],
  ['bp', 'BP'],
  ['hr', 'Pulse'],
  ['spo2', 'SpO2'],
  ['rr', 'Resp. rate'],
  ['avpu', 'Consciousness'],
  ['temp_c', 'Temp'],
  ['glucose_mgdl', 'Sugar'],
  ['gcs', 'GCS'],
  ['eta_min', 'ETA'],
];
const SEX_WORDS: Record<string, string> = { M: 'male', F: 'female', O: 'patient' };
const AVPU_WORDS: Record<string, string> = {
  A: 'alert', C: 'confused', V: 'responds to voice', P: 'responds to pain', U: 'unresponsive',
};
const CONFIRM_PROMPTS = {
  en: 'Is that correct? Say correct, or say the right number.',
  ta: 'சரியா? சரின்னு சொல்லுங்க, இல்லன்னா சரியான நம்பர் சொல்லுங்க.',
  hi: 'क्या यह सही है? सही बोलिए, या सही नंबर बताइए।',
} as const;

function language(detected: string | null): 'ta' | 'hi' | 'en' {
  const code = (detected ?? 'en').toLowerCase();
  return code.startsWith('ta') ? 'ta' : code.startsWith('hi') ? 'hi' : 'en';
}

function fmtTemp(t: number): string {
  return t.toFixed(1).replace(/0+$/, '').replace(/\.$/, '');
}

/** build_readback() in backend/app/readback.py */
export function buildReadback(a: ATMIST, prefix = 'Heard'): Readback | null {
  const v = a.vitals;
  const values: Record<string, string | null> = {
    patient: a.age !== null ? `${a.age} year ${SEX_WORDS[a.sex ?? ''] ?? ''}`.trim() : null,
    bp: v.sbp !== null && v.dbp !== null ? `${v.sbp} over ${v.dbp}` : v.sbp !== null ? String(v.sbp) : null,
    hr: v.hr !== null ? String(v.hr) : null,
    spo2: v.spo2 !== null ? String(v.spo2) : null,
    rr: v.rr !== null ? String(v.rr) : null,
    temp_c: v.temp_c !== null ? fmtTemp(v.temp_c) : null,
    glucose_mgdl: v.glucose_mgdl !== null ? String(v.glucose_mgdl) : null,
    gcs: v.gcs !== null ? String(v.gcs) : null,
    avpu: v.avpu ? AVPU_WORDS[v.avpu] ?? null : null,
    eta_min: a.eta_min !== null ? `${a.eta_min} minutes` : null,
  };
  const items: ReadbackItem[] = READBACK_ITEMS.filter(([f]) => values[f] !== null).map(([field, label]) => ({
    field,
    label,
    value: values[field] as string,
  }));
  if (!items.some((i) => i.field !== 'patient' && i.field !== 'eta_min')) return null;
  const spoken = items.map((i) => {
    if (i.field === 'patient') return i.value;
    if (i.field === 'eta_min') return `arriving in ${i.value}`;
    if (i.field === 'temp_c') return `temperature ${i.value}`;
    if (i.field === 'spo2') return `S P O 2 ${i.value}`;
    if (i.field === 'avpu') return `consciousness: ${i.value}`;
    return `${i.label} ${i.value}`;
  });
  const lang = language(a.language_detected);
  return {
    text: `${prefix}: ${spoken.join(', ')}.`,
    items,
    question_id: 'confirm_vitals',
    language: lang,
    prompt_text: CONFIRM_PROMPTS[lang],
    prompt_text_en: CONFIRM_PROMPTS.en,
  };
}

/** Case id made on the phone ("GH-" + 6 hex), carried in the packet so a later sync lands on it. */
export function newDeviceCaseId(): string {
  const bytes = new Uint8Array(3);
  crypto.getRandomValues(bytes);
  return `GH-${Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('').toUpperCase()}`;
}

/** Re-score a case after the paramedic edits a value on the phone. */
export function rescoreDeviceCase(c: CasePayload): CasePayload {
  const news2 = computeNews2(c.atmist.vitals);
  const esi = computeEsi(c.atmist, news2);
  return { ...c, scoring: { news2, esi }, updated_at: new Date().toISOString() };
}

/** Transcript -> a complete case the EMT screen can show, built with no server at all. */
export function buildDeviceCase(
  transcript: string,
  opts: { caseId?: string; base?: CasePayload | null; source?: string } = {},
): CasePayload {
  const { atmist: heard, flags } = extractOnDevice(transcript);
  const base = opts.base ?? null;
  const atmist = base ? mergeAtmist(base.atmist, heard) : heard;
  const news2 = computeNews2(atmist.vitals);
  const esi = computeEsi(atmist, news2);
  const now = new Date().toISOString();
  const allFlags: ExtractionFlag[] = [...(base?.flags ?? []), ...flags];
  return {
    id: base?.id ?? opts.caseId ?? newDeviceCaseId(),
    status: base?.status ?? 'incoming',
    bay_number: base?.bay_number ?? null,
    via_sms: true,
    created_at: base?.created_at ?? now,
    updated_at: now,
    atmist,
    scoring: { news2, esi },
    followup: null,
    flags: allFlags,
    transcript: base?.transcript ? `${base.transcript} | ${transcript}` : transcript,
    asr_provider: opts.source ?? 'on-device speech',
    llm_provider: DEVICE_PARSER,
    timeline: base?.timeline ?? [],
    latency_ms: null,
    readback: buildReadback(atmist, base ? 'Heard update' : 'Heard'),
    vitals_confirmed: false,
    vitals_confirmed_by: null,
  };
}

/** En-route update on the phone: new non-empty values win, nothing earlier is wiped. */
function mergeAtmist(base: ATMIST, extra: ATMIST): ATMIST {
  const out = structuredClone(base);
  const target = out as unknown as Record<string, unknown>;
  // Who the patient is and why they are coming are kept from the first handover
  for (const key of ['age', 'sex', 'mechanism_or_complaint'] as const) {
    if (out[key] === null && extra[key] !== null) target[key] = extra[key];
  }
  for (const key of ['time_of_onset_min', 'eta_min', 'allergies'] as const) {
    if (extra[key] !== null) target[key] = extra[key];
  }
  for (const [k, val] of Object.entries(extra.vitals)) {
    if (val !== null) (out.vitals as unknown as Record<string, unknown>)[k] = val;
  }
  for (const f of extra.injuries_findings) if (!out.injuries_findings.includes(f)) out.injuries_findings.push(f);
  for (const t of extra.treatments) if (!out.treatments.includes(t)) out.treatments.push(t);
  return out;
}

/** llm_provider of a case built on the phone; such a case is not on the server yet */
export const DEVICE_PARSER = 'on-device rules parser';

const AFFIRM = [
  'correct', 'yes', 'yeah', 'yep', 'right', 'ok', 'okay', 'confirmed', 'confirm',
  'sari', 'seri', 'sariya', 'aama', 'aamam', 'சரி', 'ஆமா', 'ஆமாம்',
  'haan', 'han', 'ji', 'sahi', 'theek', 'thik', 'bilkul', 'हाँ', 'हां', 'जी', 'सही', 'ठीक',
];
const DENY = ['no', 'wrong', 'incorrect', 'galat', 'nahi', 'illa', 'illai', 'thappu', 'தப்பு', 'இல்ல', 'नहीं', 'गलत'];

/** A spoken "yes" to the read-back with no number in it (classify_reply's confirm, on the phone). */
export function isAffirmative(text: string): boolean {
  const t = text.toLowerCase();
  if (/\d/.test(t)) return false;
  const words = t.split(/[^\p{L}\p{M}]+/u).filter(Boolean);
  return words.some((w) => AFFIRM.includes(w)) && !words.some((w) => DENY.includes(w));
}

export function devicePacket(c: CasePayload): string {
  return encodeSmsPacket(c.atmist, c.scoring.esi.level, c.id);
}
