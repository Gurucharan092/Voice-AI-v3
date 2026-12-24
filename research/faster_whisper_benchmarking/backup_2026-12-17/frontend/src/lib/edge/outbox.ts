/**
 * Handovers made on the phone without the server, kept until the ER has them.
 *
 * Transport ladder, best channel first (as in the 2G design):
 *   1. data:      the full transcript + packet (server re-reads the speech, fills what the packet
 *                 could not carry; numbers the paramedic confirmed are never changed)
 *   2. tiny data: the packet alone (~110 bytes), which often still gets through on weak GPRS/EDGE
 *   3. SMS:       the same packet through the SMS app (store-and-forward, works on pure 2G)
 * Items stay in localStorage until step 1 succeeds, so a closed tab or dead battery loses nothing,
 * and they are retried whenever the phone comes back online.
 */
import type { ATMIST, CasePayload } from '../../types/handover';
import { reconcileCase } from '../api';

export interface OutboxItem {
  caseId: string;
  packet: string;
  transcript: string;
  /** Everything the phone read: the packet has no room for sugar, temperature, GCS, allergies */
  atmist: ATMIST;
  vitalsConfirmed: boolean;
  createdAt: string;
  /** The ER has the packet (via data); SMS no longer needed */
  packetDelivered: boolean;
}

export type Delivery = 'data' | 'tiny-data' | 'sms';

const KEY = 'goldenhour.edgeOutbox';

function load(): OutboxItem[] {
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as OutboxItem[]) : [];
  } catch {
    return [];
  }
}

function save(items: OutboxItem[]): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    // Storage full / private mode: the SMS step still works
  }
  window.dispatchEvent(new Event('goldenhour-outbox'));
}

export function outboxItems(): OutboxItem[] {
  return load();
}

/** Add or refresh a case. `newWords` is appended to what was already said (en-route updates);
 * leave it empty when only the packet changed (a confirmation or a corrected chip). */
export function queueHandover(item: {
  caseId: string;
  packet: string;
  atmist: ATMIST;
  newWords?: string;
  vitalsConfirmed: boolean;
}): OutboxItem {
  const items = load();
  const existing = items.find((i) => i.caseId === item.caseId);
  const words = (item.newWords ?? '').trim();
  const next: OutboxItem = {
    caseId: item.caseId,
    packet: item.packet,
    atmist: item.atmist,
    vitalsConfirmed: item.vitalsConfirmed,
    transcript: [existing?.transcript ?? '', words].filter(Boolean).join(' | '),
    createdAt: existing?.createdAt ?? new Date().toISOString(),
    // A changed packet (a correction) has to reach the ER again
    packetDelivered: existing ? existing.packetDelivered && existing.packet === item.packet : false,
  };
  save([...items.filter((i) => i.caseId !== item.caseId), next]);
  return next;
}

function update(caseId: string, patch: Partial<OutboxItem>): void {
  save(load().map((i) => (i.caseId === caseId ? { ...i, ...patch } : i)));
}

function remove(caseId: string): void {
  save(load().filter((i) => i.caseId !== caseId));
}

/** Try data, then tiny data. Returns how it got through and the server's case, or 'sms' when
 * neither worked and the paramedic has to send the SMS. */
export async function deliver(item: OutboxItem): Promise<{ via: Delivery; serverCase: CasePayload | null }> {
  try {
    const res = await reconcileCase(
      item.caseId,
      { packet: item.packet, transcript: item.transcript, atmist: item.atmist, vitals_confirmed: item.vitalsConfirmed },
      8000,
    );
    remove(item.caseId);
    return { via: 'data', serverCase: res.case };
  } catch {
    // fall through to the smaller request
  }
  try {
    const res = await reconcileCase(item.caseId, { packet: item.packet, vitals_confirmed: item.vitalsConfirmed }, 5000);
    update(item.caseId, { packetDelivered: true });
    return { via: 'tiny-data', serverCase: res.case };
  } catch {
    return { via: 'sms', serverCase: null };
  }
}

/** Retry everything still waiting. Returns the server cases that are now fully synced. */
export async function flushOutbox(): Promise<CasePayload[]> {
  const synced: CasePayload[] = [];
  for (const item of load()) {
    const { via, serverCase } = await deliver(item);
    if (via === 'data' && serverCase) synced.push(serverCase);
    if (via === 'sms') break; // no connection at all: stop, try again later
  }
  return synced;
}
