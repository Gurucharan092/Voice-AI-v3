/**
 * On-device copy of normalize_transcript() in backend/app/extract.py: spoken units, number words
 * and Tamil / Hindi clinical terms, so "BP thonnooru by aruvathu" reads as "BP 90/60" with no server.
 * Same pattern text as the Python (see pyre.ts); `npm run test:edge` checks both give the same output.
 */
import { INDIC_PHRASES, NUMBER_WORDS } from './words';
import { esc, sub } from './pyre';

const r = String.raw;

const UNIT_WORDS =
  r`min|mins|minute|minutes|minit|hr|hrs|hour|hours|nimidam|nimisham|ghante|ghanta|` +
  r`sec|secs|second|seconds|day|days|l|lit|litre|litres|liter|liters|lpm|mg|mcg|ml|g|kg|` +
  r`unit|units|year|years|yr|yrs|saal|மினிட்ஸ்|மினிட்ஸில்|மினிட்|நிமிடம்|நிமிஷம்|மினட்|मिनट|घंटे`;
export const NOT_UNIT = r`(?!\d)(?!\s*-?\s*(?:` + UNIT_WORDS + r`)(?![A-Za-z]))`;
const VITAL_KEYWORD =
  r`(?:bp|blood pressure|pulse|hr|heart rate|spo2|spo|sats?|saturation|rr|` +
  r`resp(?:iratory)?\s*rate|resp|sugar|glucose|grbs|cbg|temp|temperature|gcs)`;
const KW_PREFIX = r`(\b` + VITAL_KEYWORD + r`\b\s*(?:is|of|at|:|=)?\s*)`;

/** Join split spoken numbers only directly after a vital keyword ("pulse 1 18" -> "pulse 118"). */
export function joinVitalNumbers(text: string): string {
  let t = sub(r`\b([12])\s+100(?:\s+and)?\s+([1-9]\d?)` + NOT_UNIT, (m) => String(Number(m[1]) * 100 + Number(m[2])), text);
  t = sub(r`\b([12])\s+100\b`, (m) => String(Number(m[1]) * 100), t);
  t = sub(KW_PREFIX + r`100(?:\s+and)?\s+([1-9]\d?)` + NOT_UNIT, (m) => m[1] + String(100 + Number(m[2])), t, 'i');
  t = sub(KW_PREFIX + r`1\s+([2-9])0\s+([1-9])` + NOT_UNIT, r`\g<1>1\2\3`, t, 'i');
  t = sub(KW_PREFIX + r`1\s+(1[0-9]|[2-9][0-9])` + NOT_UNIT, r`\g<1>1\2`, t, 'i');
  t = sub(KW_PREFIX + r`([2-9])0\s+([1-9])` + NOT_UNIT, r`\g<1>\2\3`, t, 'i');
  return t;
}

const INDIC_PATTERN = Object.keys(INDIC_PHRASES)
  .sort((a, b) => b.length - a.length)
  .map(esc)
  .join('|');
const NUMBER_PATTERN = r`(?<!\w)(` + Object.keys(NUMBER_WORDS).map(esc).join('|') + r`)(?!\w)`;

const ROMANISED_COMPLAINTS: [string, string][] = [
  [r`\bn[ae]n(?:j|g|ch)?(?:u|i|il|y)?\s*-?\s*va+[lz]+[iy]\b`, 'chest pain'],
  [r`\bmaarbu\s*-?\s*vali\b`, 'chest pain'],
  [r`\b(?:seene|sine|chhati|chati)\s+(?:mein|me|main)\s+dard\b`, 'chest pain'],
  [r`\bmoochu\s*(?:vida|vidave)?\s*(?:kashtam|kastam|sirammam)\b`, 'shortness of breath'],
  [r`\bsaans\s+(?:lene\s+mein\s+)?(?:takleef|taklif|phool)`, 'shortness of breath'],
];

export function normalizeTranscript(text: string): string {
  let norm = text.trim();

  // Single-pass longest-match substitution so "மேல்" never clobbers "ஃபீமேல்"
  norm = sub(INDIC_PATTERN, (m) => ` ${INDIC_PHRASES[m[0]]} `, norm);
  norm = sub(r`(?:^|\s)பை(?:\s|$)`, ' by ', norm);

  for (const [pattern, replacement] of ROMANISED_COMPLAINTS) {
    norm = sub(pattern, replacement, norm, 'i');
  }
  norm = sub(r`\b(?:not|no longer)\s+(?:unresponsive|unconscious)\b`, 'conscious', norm, 'i');
  norm = sub(r`\b(?:uh|um|erm)\b`, ' ', norm, 'i');

  norm = sub(NUMBER_PATTERN, (m) => NUMBER_WORDS[m[0].toLowerCase()] ?? m[0], norm, 'i');

  // Whisper writes a spoken "two" as "to": "70 to female" = 72, "BP 10 to by 68" = 102/68
  norm = sub(
    r`\b([2-9])0\s+(?:to|two)\b(?=\s*-?\s*(?:year|years|yr|yrs|female|male|f\b|m\b))`,
    r`\g<1>2`,
    norm,
    'i',
  );
  norm = sub(r`\b((?:bp|blood pressure)\s*(?:is|of|:)?\s*)10\s+(?:to|two)\b(?=\s*(?:by|over|/))`, r`\g<1>102`, norm, 'i');

  norm = joinVitalNumbers(norm);

  // Browser speech-recognition "SpO2" glitches: "Spo 2S 94", "SPO 294", "SpO 280 8" -> "SpO2 88"
  norm = sub(r`\bspo\s*2([2-9])0\s+([1-9])\b` + NOT_UNIT, r`SpO2 \1\2`, norm, 'i');
  norm = sub(r`\bspo\s*2\s*s?\s*(\d{2,3})\b`, r`SpO2 \1`, norm, 'i');
  norm = sub(r`\bspo\s*2(\d{2})\b`, r`SpO2 \1`, norm, 'i');
  norm = sub(r`\bspo2\s*(\d{2,3})\b`, r`SpO2 \1`, norm, 'i');

  // "IV" heard as "4": "4 saline", "dextrose 4 start", "4 axes established"
  norm = sub(r`\b(?:axes|axis)\s+(?=established|secured|taken)`, 'access ', norm, 'i');
  norm = sub(
    r`\b4\s+(?=(?:saline|ns|fluids?|access|line|cannula|drip|antibiotics?|dextrose|paracetamol)\b)`,
    'IV ',
    norm,
    'i',
  );
  norm = sub(r`\b(dextrose|saline|fluids?|antibiotics?|paracetamol)\s+4\b` + NOT_UNIT, r`\1 IV`, norm, 'i');

  norm = sub(r`\b(\d{2,3})\s*(?:by|over|x|×)\s*(\d{2,3})\b`, r`\1/\2`, norm, 'i');
  norm = sub(r`\bsugar\s*[:=]?\s*(\d{2,3})\b`, r`glucose \1`, norm, 'i');
  return sub(r`\s+`, ' ', norm).trim();
}

const NUMERIC_QUESTIONS = new Set(['ask_rr', 'ask_glucose', 'ask_eta', 'ask_onset']);

/** In a short answer to a number question, "twenty four" -> "20 4" -> "24". */
export function joinAnswerNumbers(normalized: string, questionId?: string | null): string {
  if (!questionId || !NUMERIC_QUESTIONS.has(questionId) || normalized.split(/\s+/).filter(Boolean).length > 8) {
    return normalized;
  }
  return sub(r`\b([2-9])0[\s-]+([1-9])\b`, (m) => String(Number(m[1]) * 10 + Number(m[2])), normalized);
}
