/**
 * On-device copy of the backend's deterministic extraction (_rule_based_fallback_parse and the
 * sanity checks of validate_and_sanitize_atmist in backend/app/extract.py). It runs on the phone
 * when the AI keys or the data connection fail. No model: it only reads numbers that were said, and
 * the paramedic confirms each one in the read-back. `npm run test:edge` checks it against Python.
 */
import type { ATMIST, AvpuCode, ExtractionFlag, Vitals } from '../../types/handover';
import { includesAny, py, search } from './pyre';
import { joinAnswerNumbers, normalizeTranscript } from './normalize';

type Sex = ATMIST['sex'];

const r = String.raw;

const SANITY_RANGES: Record<string, [number, number]> = {
  age: [0, 120],
  time_of_onset_min: [0, 10080],
  eta_min: [0, 240],
  sbp: [40, 300],
  dbp: [20, 200],
  hr: [20, 250],
  rr: [4, 60],
  spo2: [50, 100],
  temp_c: [30.0, 43.0],
  gcs: [3, 15],
  glucose_mgdl: [20, 1000],
};

const AVPU_ANSWER_WORDS: Record<string, AvpuCode> = {
  alert: 'A', a: 'A', voice: 'V', verbal: 'V', v: 'V', pain: 'P', p: 'P',
  unresponsive: 'U', u: 'U', confused: 'C', c: 'C',
};
const ALLERGY_FILLER_WORDS = new Set([
  'yes', 'yeah', 'haan', 'ok', 'he', 'she', 'is', 'has', 'the', 'patient', 'allergic', 'allergy',
  'allergies', 'to', 'drug', 'a', 'an',
]);

function emptyVitals(): Vitals {
  return { sbp: null, dbp: null, hr: null, rr: null, spo2: null, on_oxygen: null, temp_c: null, avpu: null, gcs: null, glucose_mgdl: null };
}

function int(text: string): number {
  return parseInt(text, 10);
}

function answerMinutes(lower: string): number | null {
  if (search(r`\bhalf\s+(?:an?\s+)?hour\b`, lower)) return 30;
  const m = search(r`\b(\d{1,3})\s*(hours?|hrs?|h\b|min(?:ute)?s?)?`, lower);
  if (!m) return search(r`\ban\s+hour\b`, lower) ? 60 : null;
  const qty = int(m[1]);
  return (m[2] ?? '').startsWith('h') ? qty * 60 : qty;
}

function hasTerm(lower: string, term: string): boolean {
  return py(r`(?<!\w)` + term.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&') + r`(?!\w)`).test(lower);
}

const COMPLAINT_CATALOG: [string, string[]][] = [
  ['chest pain', ['chest pain', 'chest tightness', 'seene mein dard', 'angina', 'heart attack']],
  ['suspected stroke', ['stroke', 'slurred speech', 'facial droop', 'face droop', 'one side weakness', 'left side weakness',
    'right side weakness', 'paralysis', 'left side', 'right side', 'one side', 'arm and leg', 'haath pair',
    'hath pair', 'lakwa', 'munh tedha']],
  ['road traffic accident trauma', ['accident', 'rta', 'crash', 'collision', 'motorcycle', 'hit by', 'bike slip', 'bike skid',
    'slipped from bike', 'fell from bike', 'two wheeler', 'two-wheeler']],
  ['shortness of breath', ['shortness of breath', 'breathing difficulty', 'breathless', 'asthma', 'wheezing', 'saans', 'moochu', 'mochu']],
  ['seizure', ['seizure', 'fits', 'convulsion', 'epilepsy']],
  ['head injury', ['head injury', 'hit head']],
  ['abdominal pain', ['abdominal pain', 'stomach pain', 'pet mein dard']],
  ['high fever', ['fever', 'pyrexia']],
  ['minor sprain / cut', ['sprain', 'minor cut', 'abrasion', 'allergic rash']],
  ['fracture / fall', ['fracture', 'broken bone', 'fall from', 'fell down']],
  ['poisoning / overdose', ['overdose', 'poison']],
  ['bleeding / laceration', ['bleeding', 'hemorrhage', 'laceration']],
];

const FINDING_TERMS = [
  'heavy sweating', 'sweating', 'diaphoresis', 'slurred speech', 'facial droop',
  'vomiting', 'dizziness', 'bleeding', 'wheezing', 'swelling', 'deformity', 'weakness', 'fracture',
];

const TREATMENT_TERMS: [string, string[]][] = [
  ['aspirin', ['aspirin']],
  ['IV saline', ['saline', 'iv fluids', 'normal saline', 'ns', 'iv access']],
  ['oxygen', ['oxygen', 'o2']],
  ['nebulizer', ['nebulizer', 'nebulization']],
  ['nitroglycerin', ['nitroglycerin', 'ntg', 'sorbitrate']],
  ['dextrose IV', ['dextrose', 'd50', 'glucose iv']],
  ['splint', ['splint']],
  ['CPR', ['cpr', 'compressions']],
  ['paracetamol', ['paracetamol', 'acetaminophen']],
];

/** _rule_based_fallback_parse */
export function ruleParse(normalizedTranscript: string, questionId: string | null = null): ATMIST {
  const lower = normalizedTranscript.toLowerCase();
  const vitals = emptyVitals();

  const bp =
    search(r`(?:bp|blood pressure)\s*(?:is|of|:|=|to)?\s*(\d{2,3})\s*(?:/|by|over|-)\s*(\d{2,3})`, lower) ??
    search(r`\b(\d{2,3})\s*/\s*(\d{2,3})\b`, lower);
  if (bp) {
    vitals.sbp = int(bp[1]);
    vitals.dbp = int(bp[2]);
  }
  const hr = search(r`(?:pulse|heart\s*rate|hr)\s*(?:is|of|:|=|to)?\s*(\d{2,3})`, lower);
  if (hr) vitals.hr = int(hr[1]);

  const spo2 = search(r`(?:spo2|sp\s*o2|saturation|oxygen\s*(?:level|sat)?|o2\s*sat)\s*(?:is|of|:|=|at)?\s*(\d{2,3})`, lower);
  if (spo2) vitals.spo2 = int(spo2[1]);

  if (
    includesAny(lower, ['on oxygen', 'on o2', 'oxygen started', 'o2 started', 'nasal cannula', 'mask oxygen']) ||
    search(r`\b(?:oxygen|o2)\s+(?:given|diya|di|kuduth\w*|pott\w*)\b`, lower) ||
    search(r`\b(?:oxygen|o2)\s*(?:at\s*)?\d{1,2}\s*(?:l\b|lpm|lit(?:er|re|ter)?s?\b)`, lower)
  ) {
    vitals.on_oxygen = true;
  } else if (lower.includes('room air')) {
    vitals.on_oxygen = false;
  }

  const rr = search(r`(?:rrs?|resp(?:iratory)?\s*rate|breathing\s*rate)\s*(?:is|of|:|=)?\s*(\d{1,2})`, lower);
  if (rr) vitals.rr = int(rr[1]);

  const temp = search(r`(?:temp(?:erature)?)\s*(?:is|of|:|=)?\s*(\d{2,3}(?:\.\d)?)`, lower);
  if (temp) {
    let val = parseFloat(temp[1]);
    if (val > 45.0) val = Number((((val - 32.0) * 5.0) / 9.0).toFixed(1));
    vitals.temp_c = val;
  }

  const glu = search(r`(?:glucose|sugar|rbs|blood\s*sugar)\s*(?:is|of|:|=)?\s*(\d{2,3})`, lower);
  if (glu) vitals.glucose_mgdl = int(glu[1]);

  const gcs = search(r`\bgcs\s*(?:is|of|:|=)?\s*(\d{1,2})\b`, lower);
  if (gcs) vitals.gcs = int(gcs[1]);

  // Age & sex: "48-year-old male" and "60 female" / "25 M"; the last mention wins
  const ageMatches = [
    ...lower.matchAll(py(r`\b(\d{1,3})\s*(?:-?\s*year(?:\s*-?\s*old)?|\s*yrs?\b|\s*yo\b|\s*y/o\b)`, 'g')),
    ...lower.matchAll(py(r`\b(\d{1,3})\s+(?:male|female|man|woman|lady|boy|girl|m|f)\b`, 'g')),
  ];
  let ageMatch: RegExpMatchArray | null = null;
  for (const m of ageMatches) if (!ageMatch || (m.index ?? 0) > (ageMatch.index ?? 0)) ageMatch = m;
  const age = ageMatch ? int(ageMatch[1]) : null;
  let sex: Sex = null;
  if (search(r`\b(female|woman|lady|girl|mother|aunty|she|f)\b`, lower)) sex = 'F';
  else if (search(r`\b(male|man|boy|gentleman|father|uncle|he|m)\b`, lower)) sex = 'M';

  const eta =
    search(r`(?:eta|arriving in|reach(?:ed|ing)?(?:\s+the\s+hospital)?\s+(?:in|by))\s*(?:is|of|:|=)?\s*(\d{1,3})\s*min`, lower) ??
    search(r`(\d{1,3})\s*(?:min(?:ute)?s?|nimisham)[\s-]*(?:la|mein)\b`, lower);
  let etaMin: number | null = eta ? int(eta[1]) : null;

  const onset =
    search(r`(?:since|for|onset)\s*(\d{1,3})\s*(min(?:ute)?s?|hours?|hrs?)`, lower) ??
    search(r`(\d{1,3})\s*(min(?:ute)?s?|hours?|hrs?)(?:[\s-]*(?:aa|ago|se|back|munnadi|munadi|munnaadi|pehle|pahle)\b|\s*prolong)`, lower);
  let onsetMin: number | null = null;
  if (onset) {
    const qty = int(onset[1]);
    onsetMin = onset[2].startsWith('hour') || onset[2].startsWith('hr') ? qty * 60 : qty;
  }

  // AVPU: explicit pain / voice responses before a generic "behosh"
  if (includesAny(lower, ['responds to pain', 'only to pain', 'painful', 'pain pe respond', 'avpu pain'])) vitals.avpu = 'P';
  else if (includesAny(lower, ['responds to voice', 'only to voice', 'drowsy', 'avpu voice'])) vitals.avpu = 'V';
  else if (includesAny(lower, ['unresponsive', 'not responding', 'coma', 'unconscious']) || search(r`\bbehosh\b`, lower)) vitals.avpu = 'U';
  else if (includesAny(lower, ['confused', 'disoriented'])) vitals.avpu = 'C';
  else if (questionId === 'ask_avpu' || includesAny(lower, ['alert', 'conscious', 'talking', 'oriented', 'hosh'])) {
    if (includesAny(lower, ['alert', 'conscious', 'talking', 'oriented', 'hosh', 'yes'])) vitals.avpu = 'A';
  }

  let allergies: string[] | null = null;
  const unknownAnswer = search(r`\b(?:don'?t\s+know|not\s+sure|unknown|not\s+known)\b`, lower);
  const mAllergy = search(r`allergic\s+to\s+([a-z0-9\s]+?)(?:,|and|$)`, lower);
  if (
    search(r`\b(?:no|none|nil|illai|nahi)\s*(?:known\s*)?(?:drug\s*)?allerg`, lower) ||
    search(r`\ballerg\w*\s+(?:nahi|nahin|illai|none|nil)\b`, lower) ||
    (questionId === 'ask_allergies' && !unknownAnswer && search(r`\b(?:no|none|nil|nkda|illai|nahi|nothing)\b`, lower))
  ) {
    allergies = ['none'];
  } else if (mAllergy) {
    allergies = [mAllergy[1].trim()];
  }

  let complaint: string | null = null;
  for (const [label, keywords] of COMPLAINT_CATALOG) {
    if (keywords.some((kw) => hasTerm(lower, kw))) {
      complaint = label;
      break;
    }
  }

  const findings = FINDING_TERMS.filter((f) => hasTerm(lower, f));
  let treatments = TREATMENT_TERMS.filter(([, kws]) => kws.some((k) => hasTerm(lower, k))).map(([label]) => label);
  // A drug named as an allergy was not given
  if (questionId === 'ask_allergies') {
    treatments = [];
  } else if (allergies && !(allergies.length === 1 && allergies[0] === 'none')) {
    const allergyText = allergies.join(' ').toLowerCase();
    treatments = treatments.filter((t) => !allergyText.includes(t.toLowerCase()));
  }

  if (questionId) {
    const words = lower.match(/[a-z]+/g) ?? [];
    const number = search(r`\b(\d{1,3})\b`, lower);
    if (questionId === 'ask_rr' && vitals.rr === null && number) vitals.rr = int(number[1]);
    else if (questionId === 'ask_glucose' && vitals.glucose_mgdl === null && number) vitals.glucose_mgdl = int(number[1]);
    else if (questionId === 'ask_eta' && etaMin === null) etaMin = answerMinutes(lower);
    else if (questionId === 'ask_onset' && onsetMin === null) onsetMin = answerMinutes(lower);
    else if (questionId === 'ask_avpu' && vitals.avpu === null && words.length <= 4) {
      vitals.avpu = words.map((w) => AVPU_ANSWER_WORDS[w]).find(Boolean) ?? null;
    } else if (questionId === 'ask_allergies' && allergies === null && words.length) {
      if (unknownAnswer) allergies = ['unknown'];
      else {
        const named = words.filter((w) => !ALLERGY_FILLER_WORDS.has(w));
        if (named.length && named.length <= 4) allergies = [named.join(' ')];
        else if (!named.length && words.some((w) => ['yes', 'yeah', 'haan'].includes(w))) allergies = ['yes - drug not specified'];
      }
    }
  }

  const lang = includesAny(lower, ['irukku', 'kuduthutom', 'vandhuduvom', 'illai', 'moochu'])
    ? 'ta-en'
    : includesAny(lower, ['hai', 'nahi', 'pahunch', 'dard', 'saans'])
      ? 'hi-en'
      : 'en';

  return {
    age,
    sex,
    time_of_onset_min: onsetMin,
    mechanism_or_complaint: complaint,
    injuries_findings: findings,
    vitals,
    treatments,
    allergies,
    eta_min: etaMin,
    language_detected: lang,
  };
}

function numericTokens(text: string): Set<string> {
  return new Set(text.match(/\d+(?:\.\d+)?/g) ?? []);
}

/** The sanity checks of validate_and_sanitize_atmist that apply to the rules parser's output. */
export function sanitize(atmist: ATMIST, normalized: string): { atmist: ATMIST; flags: ExtractionFlag[] } {
  const flags: ExtractionFlag[] = [];
  const out: ATMIST = structuredClone(atmist);
  const top = out as unknown as Record<string, number | null>;
  for (const field of ['age', 'time_of_onset_min', 'eta_min']) {
    const val = top[field];
    if (val === null || val === undefined) continue;
    const [lo, hi] = SANITY_RANGES[field];
    if (val < lo || val > hi) {
      flags.push({ field, raw_value: val, reason: 'Out of sanity range - please confirm' });
      top[field] = null;
    }
  }
  const nums = numericTokens(normalized);
  const v = out.vitals as unknown as Record<string, number | null>;
  for (const field of ['sbp', 'dbp', 'hr', 'rr', 'spo2', 'temp_c', 'gcs', 'glucose_mgdl']) {
    const num = v[field];
    if (num === null || num === undefined) continue;
    const [lo, hi] = SANITY_RANGES[field];
    if (num < lo || num > hi) {
      flags.push({ field: `vitals.${field}`, raw_value: num, reason: 'Out of sanity range - please confirm' });
      v[field] = null;
      continue;
    }
    const asText = field === 'temp_c' ? String(num) : String(num);
    const saidInF = field === 'temp_c' && nums.has(String(Math.round((num * 9) / 5 + 32)));
    if (!nums.has(asText) && !nums.has(String(Math.trunc(num))) && !saidInF) {
      flags.push({ field: `vitals.${field}`, raw_value: num, reason: 'Digits absent from transcript - please confirm' });
      v[field] = null;
    }
  }
  return { atmist: out, flags };
}

export interface DeviceExtraction {
  atmist: ATMIST;
  flags: ExtractionFlag[];
  normalized: string;
}

/** Transcript -> checked ATMIST, entirely on the phone. */
export function extractOnDevice(transcript: string, questionId: string | null = null): DeviceExtraction {
  const normalized = joinAnswerNumbers(normalizeTranscript(transcript), questionId);
  const { atmist, flags } = sanitize(ruleParse(normalized, questionId), normalized);
  return { atmist, flags, normalized };
}
