import type { ATMIST } from '../types/handover';

function slug(text: string, maxLen = 18): string {
  const cleaned = text
    .trim()
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
  return cleaned.slice(0, maxLen) || 'HANDOVER';
}

/** 'GH-A1B2C3' -> '#A1B2C3' so the ER updates the same case instead of creating a duplicate. */
export function caseRefToken(caseId?: string | null): string | null {
  if (!caseId) return null;
  const ref = caseId.toUpperCase().replace(/^GH-/, '').replace(/[^A-Z0-9]/g, '');
  return ref.length >= 4 ? `#${ref.slice(0, 8)}` : null;
}

/** CRC-16/CCITT-FALSE, the same as crc16() in backend/app/sms.py. */
export function crc16(text: string): number {
  let crc = 0xffff;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    crc ^= (code < 128 ? code : 63) << 8; // non-ASCII never occurs in a packet; '?' like Python's errors="replace"
    for (let b = 0; b < 8; b++) {
      crc = crc & 0x8000 ? ((crc << 1) ^ 0x1021) & 0xffff : (crc << 1) & 0xffff;
    }
  }
  return crc;
}

/** Last token "CK" + 4 hex: lets the ER server reject an SMS that arrived cut short or changed. */
export function addChecksum(body: string): string {
  return `${body}|CK${crc16(body).toString(16).toUpperCase().padStart(4, '0')}`;
}

const CHECKSUM_TOKEN_LEN = 7; // "|CK" + 4 hex

export function encodeSmsPacket(atmist: ATMIST, esiLevel: number, caseId?: string | null): string {
  const parts: string[] = ['GH1'];
  const sex = atmist.sex || 'U';
  const age = atmist.age !== null && atmist.age !== undefined ? String(atmist.age) : '?';
  parts.push(`${sex}${age}`);

  let comp = slug(atmist.mechanism_or_complaint || 'HANDOVER', 18);
  if (atmist.time_of_onset_min !== null && atmist.time_of_onset_min !== undefined) {
    comp = `${comp}_${atmist.time_of_onset_min}M`;
  }
  parts.push(comp);

  const v = atmist.vitals;
  if (v.sbp !== null && v.sbp !== undefined) {
    parts.push(v.dbp !== null && v.dbp !== undefined ? `BP${v.sbp}/${v.dbp}` : `BP${v.sbp}`);
  }
  if (v.hr !== null && v.hr !== undefined) parts.push(`HR${v.hr}`);
  if (v.spo2 !== null && v.spo2 !== undefined) parts.push(`SPO${v.spo2}`);
  if (v.rr !== null && v.rr !== undefined) parts.push(`RR${v.rr}`);
  if (v.avpu) parts.push(`AVPU${v.avpu}`);
  if (atmist.treatments.length > 0) parts.push(slug(atmist.treatments[0], 14));
  parts.push(`ESI${esiLevel}`);
  if (atmist.eta_min !== null && atmist.eta_min !== undefined) parts.push(`ETA${atmist.eta_min}M`);

  const ref = caseRefToken(caseId);
  if (ref) parts.push(ref);

  // The body leaves room for the checksum token, so the whole SMS stays under 160 characters
  const limit = 160 - CHECKSUM_TOKEN_LEN;
  let packet = parts.join('|');
  if (packet.length >= limit) {
    parts[2] = slug(atmist.mechanism_or_complaint || 'CASE', 12);
    packet = parts.join('|');
  }
  if (packet.length >= limit && ref) {
    const head = parts.slice(0, -1).join('|').slice(0, limit - 2 - ref.length).replace(/\|+$/, '');
    packet = `${head}|${ref}`;
  }
  if (packet.length >= limit) packet = packet.slice(0, limit - 1).replace(/\|+$/, '');
  return addChecksum(packet);
}

const ER_SMS_NUMBER = ((import.meta as { env?: Record<string, string | undefined> }).env?.VITE_ER_SMS_NUMBER || '').trim();

function isIOS(): boolean {
  if (typeof navigator === 'undefined') return false;
  return /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}

/** Pre-filled SMS link. iOS separates the body with '&', Android with '?'. */
export function buildSmsHref(packet: string, number: string = ER_SMS_NUMBER): string {
  const sep = isIOS() ? '&' : '?';
  return `sms:${number}${sep}body=${encodeURIComponent(packet)}`;
}

export const erSmsNumberConfigured = ER_SMS_NUMBER.length > 0;

