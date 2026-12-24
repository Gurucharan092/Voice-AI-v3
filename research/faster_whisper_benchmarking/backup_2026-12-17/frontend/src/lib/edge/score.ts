/**
 * On-device copy of the deterministic NEWS2 and ESI engines (backend/app/scoring/news2.py, esi.py),
 * so the phone can show triage and fill the 2G packet with no server. The ER server always
 * recomputes both from the vitals it receives; this copy is for the paramedic's screen.
 */
import type { ATMIST, BayPrepItem, ESIResult, NEWS2Result, ParameterScore, Vitals } from '../../types/handover';
import { esc, py, pyFloat } from './pyre';

const r = String.raw;

function ps(parameter: string, value: unknown, score: number | null, band: string, rule: string): ParameterScore {
  return { parameter, value, score, band, rule };
}

function scoreRespRate(rr: number | null): ParameterScore {
  if (rr === null) return ps('Resp. rate', null, null, 'missing', 'Resp. rate not recorded');
  if (rr <= 8) return ps('Resp. rate', rr, 3, '<=8', `RR ${rr} <=8 -> 3 points`);
  if (rr >= 9 && rr <= 11) return ps('Resp. rate', rr, 1, '9-11', `RR ${rr} in 9-11 -> 1 point`);
  if (rr >= 12 && rr <= 20) return ps('Resp. rate', rr, 0, '12-20', `RR ${rr} in 12-20 -> 0 points`);
  if (rr >= 21 && rr <= 24) return ps('Resp. rate', rr, 2, '21-24', `RR ${rr} in 21-24 -> 2 points`);
  return ps('Resp. rate', rr, 3, '>=25', `RR ${rr} >=25 -> 3 points`);
}

function scoreSpo2(spo2: number | null): ParameterScore {
  if (spo2 === null) return ps('SpO2', null, null, 'missing', 'SpO2 not recorded');
  if (spo2 <= 91) return ps('SpO2', spo2, 3, '<=91', `SpO2 ${spo2}% <=91 -> 3 points`);
  if (spo2 >= 92 && spo2 <= 93) return ps('SpO2', spo2, 2, '92-93', `SpO2 ${spo2}% in 92-93 -> 2 points`);
  if (spo2 >= 94 && spo2 <= 95) return ps('SpO2', spo2, 1, '94-95', `SpO2 ${spo2}% in 94-95 -> 1 point`);
  return ps('SpO2', spo2, 0, '>=96', `SpO2 ${spo2}% >=96 -> 0 points`);
}

function scoreOnOxygen(on: boolean | null): ParameterScore {
  if (on === null) return ps('On oxygen', null, null, 'missing', 'Oxygen status not recorded');
  if (on) return ps('On oxygen', true, 2, 'yes', 'On supplemental O2 -> 2 points');
  return ps('On oxygen', false, 0, 'no', 'Room air -> 0 points');
}

function scoreSbp(sbp: number | null): ParameterScore {
  if (sbp === null) return ps('Systolic BP', null, null, 'missing', 'SBP not recorded');
  if (sbp <= 90) return ps('Systolic BP', sbp, 3, '<=90', `SBP ${sbp} <=90 -> 3 points`);
  if (sbp >= 91 && sbp <= 100) return ps('Systolic BP', sbp, 2, '91-100', `SBP ${sbp} in 91-100 -> 2 points`);
  if (sbp >= 101 && sbp <= 110) return ps('Systolic BP', sbp, 1, '101-110', `SBP ${sbp} in 101-110 -> 1 point`);
  if (sbp >= 111 && sbp <= 219) return ps('Systolic BP', sbp, 0, '111-219', `SBP ${sbp} in 111-219 -> 0 points`);
  return ps('Systolic BP', sbp, 3, '>=220', `SBP ${sbp} >=220 -> 3 points`);
}

function scoreHr(hr: number | null): ParameterScore {
  if (hr === null) return ps('Pulse', null, null, 'missing', 'Pulse not recorded');
  if (hr <= 40) return ps('Pulse', hr, 3, '<=40', `HR ${hr} <=40 -> 3 points`);
  if (hr >= 41 && hr <= 50) return ps('Pulse', hr, 1, '41-50', `HR ${hr} in 41-50 -> 1 point`);
  if (hr >= 51 && hr <= 90) return ps('Pulse', hr, 0, '51-90', `HR ${hr} in 51-90 -> 0 points`);
  if (hr >= 91 && hr <= 110) return ps('Pulse', hr, 1, '91-110', `HR ${hr} in 91-110 -> 1 point`);
  if (hr >= 111 && hr <= 130) return ps('Pulse', hr, 2, '111-130', `HR ${hr} in 111-130 -> 2 points`);
  return ps('Pulse', hr, 3, '>=131', `HR ${hr} >=131 -> 3 points`);
}

function scoreConsciousness(avpu: string | null): ParameterScore {
  if (avpu === null) return ps('Consciousness', null, null, 'missing', 'AVPU not recorded');
  const norm = avpu.trim().toUpperCase();
  if (norm === 'A') return ps('Consciousness', 'A', 0, 'Alert', 'AVPU Alert -> 0 points');
  return ps('Consciousness', norm, 3, 'C/V/P/U', `AVPU ${norm} (non-Alert) -> 3 points`);
}

function scoreTemperature(t: number | null): ParameterScore {
  if (t === null) return ps('Temperature', null, null, 'missing', 'Temperature not recorded');
  const s = pyFloat(t);
  if (t <= 35.0) return ps('Temperature', t, 3, '<=35.0', `Temp ${s}C <=35.0 -> 3 points`);
  if (t >= 35.1 && t <= 36.0) return ps('Temperature', t, 1, '35.1-36.0', `Temp ${s}C in 35.1-36.0 -> 1 point`);
  if (t >= 36.1 && t <= 38.0) return ps('Temperature', t, 0, '36.1-38.0', `Temp ${s}C in 36.1-38.0 -> 0 points`);
  if (t >= 38.1 && t <= 39.0) return ps('Temperature', t, 1, '38.1-39.0', `Temp ${s}C in 38.1-39.0 -> 1 point`);
  return ps('Temperature', t, 2, '>=39.1', `Temp ${s}C >=39.1 -> 2 points`);
}

export function computeNews2(v: Vitals): NEWS2Result {
  const items = [
    scoreRespRate(v.rr),
    scoreSpo2(v.spo2),
    scoreOnOxygen(v.on_oxygen),
    scoreSbp(v.sbp),
    scoreHr(v.hr),
    scoreConsciousness(v.avpu),
    scoreTemperature(v.temp_c),
  ];
  const missing = items.filter((i) => i.score === null).map((i) => i.parameter);
  const scored = items.filter((i) => i.score !== null).map((i) => i.score as number);
  const total = scored.reduce((a, b) => a + b, 0);
  const anyThree = scored.some((s) => s === 3);
  const band: NEWS2Result['risk_band'] = total >= 7 ? 'high' : total >= 5 ? 'medium' : anyThree ? 'low-medium' : 'low';
  return {
    total_score: total,
    risk_band: band,
    is_partial: missing.length > 0,
    missing_parameters: missing,
    parameter_scores: items,
    any_single_three: anyThree,
  };
}

const CHEST_PAIN_TERMS = ['chest pain', 'angina', 'cardiac', 'stemi', 'heart attack', 'tightness'];
const STROKE_TERMS = ['stroke', 'fast-positive', 'fast positive', 'slurred', 'facial droop', 'hemiparesis', 'aphasia'];
const TRAUMA_TERMS = ['trauma', 'rta', 'accident', 'crash', 'fracture', 'hemorrhage', 'stab', 'crush'];
const CARDIAC_ARREST_TERMS = ['pulseless', 'cardiac arrest', 'apnoea', 'apnea', 'not breathing', 'cpr'];
const HIGH_RISK_TERMS = ['shortness of breath', 'dyspnea', 'seizure', 'anaphylaxis', 'poisoning', 'overdose', 'unconscious', 'syncope'];
const MINOR_TERMS = ['minor', 'sprain', 'cut', 'laceration', 'abrasion', 'bruise', 'contusion', 'rash', 'refill', 'mild'];
const NOT_MINOR_TERMS = ['bleeding', 'hemorrhage', 'haemorrhage', 'deep', 'amputation', 'stab', 'gunshot', 'crush', 'head injury'];

function combinedText(a: ATMIST): string {
  return [a.mechanism_or_complaint ?? '', ...(a.injuries_findings ?? [])].join(' ').toLowerCase();
}

function hasAny(text: string, terms: string[]): boolean {
  return terms.some((t) => py(r`(?<!\w)` + esc(t) + r`(?!\w)`).test(text));
}

export function buildBayPrep(a: ATMIST, checked: Record<string, boolean> = {}): BayPrepItem[] {
  const text = combinedText(a);
  const v = a.vitals;
  const items: BayPrepItem[] = [];
  const add = (id: string, label: string, reason: string) => {
    if (!items.some((i) => i.id === id)) items.push({ id, label, reason, checked: checked[id] ?? false });
  };
  if (hasAny(text, CHEST_PAIN_TERMS)) {
    add('ecg_12', '12-lead ECG at bedside', 'Trigger: chest pain');
    add('cath_lab', 'Cath lab pre-alert', 'Trigger: suspected acute coronary syndrome');
  }
  if (hasAny(text, STROKE_TERMS)) {
    add('ct_head', 'CT head STAT slot', 'Trigger: stroke / FAST-positive signs');
    add('stroke_team', 'Activate stroke team', 'Trigger: stroke / FAST-positive signs');
  }
  if (hasAny(text, TRAUMA_TERMS) && v.sbp !== null && v.sbp <= 90) {
    add('oneg_blood', '2 units O-negative PRBCs', `Trigger: major trauma + SBP ${v.sbp} <=90`);
    add('trauma_bay', 'Prep Trauma / Resus bay', `Trigger: major trauma + SBP ${v.sbp} <=90`);
  }
  if (v.sbp !== null && v.sbp <= 90) add('iv_bolus', '2 large-bore IVs + NS bolus', `Trigger: hypotension (SBP ${v.sbp} <=90)`);
  if (v.spo2 !== null && v.spo2 <= 93) add('o2_airway', 'High-flow O2 + airway kit', `Trigger: hypoxia (SpO2 ${v.spo2}% <=93)`);
  if (v.glucose_mgdl !== null && v.glucose_mgdl < 70) {
    add('dextrose', 'IV Dextrose (D50) ready', `Trigger: hypoglycemia (glucose ${v.glucose_mgdl} mg/dL)`);
  }
  if (v.avpu === 'P' || v.avpu === 'U' || (v.gcs !== null && v.gcs <= 8)) {
    add('airway_suction', 'Intubation tray + suction ready', 'Trigger: severe altered consciousness');
  }
  if (!items.length) add('triage_bed', 'Standard triage monitoring bay', 'Baseline intake preparation');
  return items;
}

export function computeEsi(a: ATMIST, news2: NEWS2Result): ESIResult {
  const v = a.vitals;
  const text = combinedText(a);
  const traces: string[] = [];
  const isChestPain = hasAny(text, CHEST_PAIN_TERMS);
  const isStroke = hasAny(text, STROKE_TERMS);
  const isTrauma = hasAny(text, TRAUMA_TERMS);
  const isArrest = hasAny(text, CARDIAC_ARREST_TERMS);
  const isHighRisk = hasAny(text, HIGH_RISK_TERMS);
  const bayPrep = buildBayPrep(a);
  const result = (level: ESIResult['level'], label: string): ESIResult => ({ level, label, rule_trace: traces, bay_prep: bayPrep });

  if (isArrest || v.hr === 0) traces.push('ESI-1: Cardiac arrest / apnoea / pulseless presentation');
  if (v.avpu === 'U' || (v.gcs !== null && v.gcs <= 8)) traces.push('ESI-1: Unresponsive (AVPU=U or GCS<=8) -> immediate airway protection');
  if (v.rr !== null && v.rr <= 6) traces.push(`ESI-1: Severe bradypnoea (RR ${v.rr} <=6)`);
  if (v.spo2 !== null && v.spo2 < 85) traces.push(`ESI-1: Critical hypoxia (SpO2 ${v.spo2}% <85)`);
  if (v.sbp !== null && v.sbp <= 80) traces.push(`ESI-1: Severe shock (SBP ${v.sbp} <=80)`);
  if (v.sbp !== null && v.sbp <= 90 && (isChestPain || isTrauma || (v.hr !== null && v.hr >= 110))) {
    traces.push(
      `ESI-1: Cardiogenic/hemorrhagic shock criteria (SBP ${v.sbp} <=90 with acute chest pain/trauma/tachycardia) [prototype rule, not clinically validated]`,
    );
  }
  if (traces.length) return result(1, 'ESI 1 - Resuscitation');

  if (isChestPain) traces.push('ESI-2: High-risk complaint (acute chest pain)');
  if (isStroke) traces.push('ESI-2: High-risk complaint (suspected stroke / FAST-positive)');
  if (isHighRisk) traces.push('ESI-2: High-risk presentation');
  if (v.avpu === 'C' || v.avpu === 'V' || v.avpu === 'P' || (v.gcs !== null && v.gcs >= 9 && v.gcs <= 14)) {
    traces.push(`ESI-2: Altered mental status (AVPU=${v.avpu ?? 'None'}, GCS=${v.gcs ?? 'None'})`);
  }
  if (v.sbp !== null && v.sbp <= 90) traces.push(`ESI-2: Danger-zone hypotension (SBP ${v.sbp} <=90)`);
  if (v.spo2 !== null && v.spo2 <= 91) traces.push(`ESI-2: Danger-zone hypoxia (SpO2 ${v.spo2}% <=91)`);
  if (v.rr !== null && v.rr >= 25) traces.push(`ESI-2: Danger-zone tachypnoea (RR ${v.rr} >=25)`);
  if (v.hr !== null && (v.hr >= 131 || v.hr <= 40)) traces.push(`ESI-2: Danger-zone heart rate (HR ${v.hr})`);
  if (news2.total_score >= 7) traces.push(`ESI-2: NEWS2 high clinical risk (score ${news2.total_score} >=7)`);
  if (traces.length) return result(2, 'ESI 2 - Emergent');

  const dangerBump = news2.total_score >= 5 || (v.spo2 !== null && v.spo2 <= 93) || (v.hr !== null && v.hr >= 111);
  if (dangerBump) {
    traces.push(`ESI-2: Bumped from ESI-3 due to danger-zone vitals / NEWS2 ${news2.total_score}`);
    return result(2, 'ESI 2 - Emergent');
  }
  const isMinor = hasAny(text, MINOR_TERMS) && !hasAny(text, NOT_MINOR_TERMS);
  if (isTrauma || a.treatments.length || (a.injuries_findings.length && !isMinor)) {
    traces.push('ESI-3: Urgent care, >=2 expected resources (labs/imaging/IV)');
    return result(3, 'ESI 3 - Urgent');
  }
  if (!a.mechanism_or_complaint) {
    traces.push('ESI-3 (provisional): complaint not given yet; ESI 4-5 only once it is known');
    return result(3, 'ESI 3 - Provisional');
  }
  if (!hasAny(text, ['refill', 'checkup'])) {
    traces.push('ESI-4: Less urgent, 1 expected resource');
    return result(4, 'ESI 4 - Less Urgent');
  }
  traces.push('ESI-5: Non-urgent, 0 expected resources');
  return result(5, 'ESI 5 - Non-Urgent');
}
