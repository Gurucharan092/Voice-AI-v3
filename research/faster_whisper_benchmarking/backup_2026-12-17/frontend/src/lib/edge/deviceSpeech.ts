/**
 * The phone's own speech recognition, for when cloud speech-to-text is down.
 *
 * Chrome on Android / desktop can recognise speech fully on the device once a language pack is
 * downloaded (SpeechRecognition.available / install, `processLocally`). That pack is the "download
 * the model once while online" step: afterwards speech works with no data at all. Where the
 * browser has no on-device mode, recognition still works but needs a connection to the browser's
 * own service, and typing is the last fallback.
 */

export type OnDeviceSpeechState = 'available' | 'downloadable' | 'downloading' | 'unavailable' | 'unsupported';

interface OnDeviceOptions {
  langs: string[];
  processLocally: boolean;
}

interface SpeechRecognitionStatic {
  available?: (opts: OnDeviceOptions) => Promise<string>;
  install?: (opts: OnDeviceOptions) => Promise<boolean>;
}

function ctor(): SpeechRecognitionStatic | null {
  const w = window as unknown as { SpeechRecognition?: SpeechRecognitionStatic; webkitSpeechRecognition?: SpeechRecognitionStatic };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function deviceSpeechSupported(): boolean {
  return ctor() !== null;
}

export async function onDeviceSpeechState(lang: string): Promise<OnDeviceSpeechState> {
  const SR = ctor();
  if (!SR?.available) return 'unsupported';
  try {
    const state = await SR.available({ langs: [lang], processLocally: true });
    return (['available', 'downloadable', 'downloading', 'unavailable'] as const).includes(state as never)
      ? (state as OnDeviceSpeechState)
      : 'unavailable';
  } catch {
    return 'unsupported';
  }
}

/** Download the language pack (needs a tap: browsers only allow it from a user gesture). */
export async function installOnDeviceSpeech(lang: string): Promise<boolean> {
  const SR = ctor();
  if (!SR?.install) return false;
  try {
    return await SR.install({ langs: [lang], processLocally: true });
  } catch {
    return false;
  }
}

/** Ask a recognizer instance to stay on the device (ignored by browsers without the feature). */
export function keepOnDevice(rec: object): void {
  if ('processLocally' in rec) {
    (rec as { processLocally: boolean }).processLocally = true;
  }
}

/** Must match NO_AUDIO_MARKER in backend/app/asr.py: "no audio, use the phone's transcript". */
export const NO_AUDIO_MARKER = 'GH-NO-AUDIO';

/**
 * Android Chrome cannot record the microphone and run speech recognition on it at the same time:
 * one of them gets silence. There the phone only runs speech recognition and sends the text.
 */
export function needsSpeechOnly(): boolean {
  return /Android/i.test(navigator.userAgent);
}

const CLINICAL_WORDS =
  /\b(bp|blood pressure|pulse|heart rate|spo2|sp o2|saturation|oxygen|sugar|glucose|temp|temperature|rr|resp|gcs|eta|minutes?|years?|male|female|by|over)\b/gi;

/**
 * The recogniser offers a few guesses per phrase. A handover is mostly numbers, so prefer the guess
 * that kept the most numbers and vital-sign words; on a tie keep the recogniser's own first choice.
 */
export function bestAlternative(alternatives: ArrayLike<{ transcript: string }>): string {
  let best = '';
  let bestScore = -1;
  for (let i = 0; i < alternatives.length; i++) {
    const text = alternatives[i]?.transcript ?? '';
    const digits = (text.match(/\d+/g) ?? []).length;
    const words = (text.match(CLINICAL_WORDS) ?? []).length;
    const score = digits * 3 + words;
    if (score > bestScore) {
      best = text;
      bestScore = score;
    }
  }
  return best;
}

/** Speech errors after which restarting the recogniser cannot help. */
export const FATAL_SPEECH_ERRORS = new Set([
  'not-allowed',
  'service-not-allowed',
  'audio-capture',
  'network',
  'language-not-supported',
]);

export function speechErrorMessage(code: string, offline: boolean): string {
  switch (code) {
    case 'not-allowed':
    case 'service-not-allowed':
      return 'Phone speech recognition is blocked: allow the microphone for this site, or type the handover below.';
    case 'audio-capture':
      return 'The microphone is busy or missing: close other apps using it, or type the handover below.';
    case 'network':
      return offline
        ? 'This browser needs data for speech recognition. Download the offline speech pack when you have signal; for now type the handover below.'
        : 'The browser speech service could not be reached. Try again, or type the handover below.';
    case 'language-not-supported':
      return 'This language is not available for speech recognition here: pick English, or type the handover below.';
    default:
      return 'The phone heard nothing: speak closer to the phone, or type the handover below.';
  }
}
