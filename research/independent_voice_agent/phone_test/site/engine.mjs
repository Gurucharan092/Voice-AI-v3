// Runs AI4Bharat's IndicConformer inside the browser. No audio leaves the device.
// Features follow sherpa-onnx's NeMo settings. Texts are close to sherpa-onnx's, not always identical: the compressed model is sensitive to tiny rounding.
import * as ort from './ort.wasm.min.mjs';

const RATE = 16000, WIN = 400, HOP = 160, FFT = 512, MELS = 80;

const hzToMel = (f) => (f < 1000 ? (3 * f) / 200 : 15 + (27 * Math.log(f / 1000)) / Math.log(6.4));
const melToHz = (m) => (m < 15 ? (200 * m) / 3 : 1000 * Math.exp((Math.log(6.4) * (m - 15)) / 27));
const FILTERS = (() => {
  const top = hzToMel(RATE / 2), points = Array.from({ length: MELS + 2 }, (_, i) => melToHz((top * i) / (MELS + 1)));
  return Array.from({ length: MELS }, (_, m) => {
    const [a, b, c] = points.slice(m, m + 3), weights = [];
    for (let k = 0; k <= FFT / 2; k++) {
      const f = (k * RATE) / FFT, w = Math.max(0, Math.min((f - a) / (b - a), (c - f) / (c - b)));
      if (w > 0) weights.push([k, (w * 2) / (c - a)]);
    }
    return weights;
  });
})();
const WINDOW = Float64Array.from({ length: WIN }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (WIN - 1)));
const COS = Float64Array.from({ length: FFT / 2 }, (_, i) => Math.cos((-2 * Math.PI * i) / FFT));
const SIN = Float64Array.from({ length: FFT / 2 }, (_, i) => Math.sin((-2 * Math.PI * i) / FFT));
const REVERSED = Uint16Array.from({ length: FFT }, (_, i) => { let r = 0; for (let b = 0; b < 9; b++) r |= ((i >> b) & 1) << (8 - b); return r; });

export function features(samples) {
  const frames = Math.floor((samples.length + HOP / 2) / HOP), out = new Float32Array(MELS * frames);
  const re = new Float64Array(FFT), im = new Float64Array(FFT), x = new Float64Array(WIN);
  for (let t = 0; t < frames; t++) {
    const start = t * HOP + HOP / 2 - WIN / 2;
    for (let i = 0; i < WIN; i++) {
      let s = start + i;
      while (s < 0 || s >= samples.length) s = s < 0 ? -s - 1 : 2 * samples.length - 1 - s; // mirrored edges
      x[i] = samples[s];
    }
    for (let i = WIN - 1; i > 0; i--) x[i] -= 0.97 * x[i - 1];
    x[0] -= 0.97 * x[0];
    re.fill(0); im.fill(0);
    for (let i = 0; i < WIN; i++) re[i] = x[i] * WINDOW[i];
    for (let i = 0; i < FFT; i++) { const j = REVERSED[i]; if (j > i) { const v = re[i]; re[i] = re[j]; re[j] = v; } }
    for (let size = 2; size <= FFT; size *= 2) {
      const half = size / 2, step = FFT / size;
      for (let i = 0; i < FFT; i += size) for (let j = 0; j < half; j++) {
        const a = i + j, b = a + half, wr = COS[j * step], wi = SIN[j * step];
        const vr = re[b] * wr - im[b] * wi, vi = re[b] * wi + im[b] * wr;
        re[b] = re[a] - vr; im[b] = im[a] - vi; re[a] += vr; im[a] += vi;
      }
    }
    for (let m = 0; m < MELS; m++) {
      let e = 0;
      for (const [k, w] of FILTERS[m]) e += w * (re[k] * re[k] + im[k] * im[k]);
      out[m * frames + t] = Math.log(Math.max(e, 1.1920929e-7));
    }
  }
  for (let m = 0; m < MELS; m++) { // every mel band: mean 0, spread 1
    const row = out.subarray(m * frames, (m + 1) * frames);
    let mean = 0, spread = 0;
    for (const v of row) mean += v;
    mean /= frames;
    for (const v of row) spread += (v - mean) ** 2;
    spread = Math.sqrt(spread / frames) + 1e-5;
    for (let t = 0; t < frames; t++) row[t] = (row[t] - mean) / spread;
  }
  return { data: out, frames };
}

/** Cut the recording at its quietest moments, into pieces of at most `seconds`. */
export function cut(samples, seconds) {
  const step = RATE / 50, n = Math.floor(samples.length / step), loud = new Float32Array(n);
  for (let i = 0; i < n; i++) { let s = 0; for (let j = 0; j < step; j++) s += samples[i * step + j] ** 2; loud[i] = Math.sqrt(s / step); }
  const smooth = loud.map((_, i) => { let s = 0, c = 0; for (let j = Math.max(0, i - 7); j <= Math.min(n - 1, i + 7); j++) { s += loud[j]; c++; } return s / c; });
  const pieces = [];
  let start = 0;
  while (n - start > seconds * 50) {
    let best = start + Math.floor(seconds * 25);
    for (let i = best; i < start + seconds * 50; i++) if (smooth[i] < smooth[best]) best = i;
    pieces.push([start * step, best * step]);
    start = best;
  }
  pieces.push([start * step, samples.length]);
  return pieces;
}

export const spent = { features: 0, model: 0, words: 0 }; // where the time goes, in ms
const timed = async (what, work) => { const at = performance.now(); try { return await work(); } finally { spent[what] += performance.now() - at; } };

const largest = (a, from, size) => { let b = from; for (let i = from + 1; i < from + size; i++) if (a[i] > a[b]) b = i; return b - from; };

// The Hindi file is a 22-language model whose output is kept to Hindi's 256 word pieces. Its other blocks write nothing,
// so Telugu has a model of its own (IndicConformer Telugu, CTC, 256 word pieces + blank).
const SHARED = { hi: 6 };
// English: NVIDIA Parakeet TDT-CTC 110M (its CTC part, sherpa-onnx int8 export, CC-BY-4.0), the same kind of model as the Telugu one
const CTC = new Set(['te', 'en']);

export async function load(language, get, threads = 1) {
  ort.env.wasm.numThreads = threads;
  const folder = `models/${language in SHARED ? 'hi' : language}/`, open = async (f) => ort.InferenceSession.create(await get(folder + f), { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
  const tokens = new TextDecoder().decode(await get(folder + (language === 'te' ? 'vocab.txt' : 'tokens.txt'))).split('\n').filter(Boolean).map((l) => l.slice(0, l.lastIndexOf(' ')));
  const blank = tokens.length - 1, text = (ids) => ids.map((i) => tokens[i]).join('').replace(/▁/g, ' ').trim();
  if (CTC.has(language)) {
    const model = await open('model.int8.onnx');
    return async (samples) => {
      const { data, frames } = await timed('features', () => features(samples));
      const r = await timed('model', () => model.run({ audio_signal: new ort.Tensor('float32', data, [1, MELS, frames]), length: new ort.Tensor('int64', BigInt64Array.of(BigInt(frames)), [1]) }));
      const p = r.logprobs, size = p.dims[2], ids = [];
      for (let t = 0, last = -1; t < p.dims[1]; t++) { const k = largest(p.data, t * size, size); if (k !== last && k !== blank) ids.push(k); last = k; }
      return text(ids);
    };
  }
  if (language in SHARED) {
    const from = SHARED[language] * 256;
    const model = await open('model.int8.onnx');
    return async (samples) => {
      const { data, frames } = await timed('features', () => features(samples));
      const r = await timed('model', () => model.run({ processed_signal: new ort.Tensor('float32', data, [1, MELS, frames]), processed_signal_length: new ort.Tensor('int64', BigInt64Array.of(BigInt(frames)), [1]) }));
      const p = r.log_probs, size = p.dims[2], ids = [];
      for (let t = 0, last = -1; t < p.dims[1]; t++) { let k = from + largest(p.data, t * size + from, 256); if (p.data[t * size + blank] >= p.data[t * size + k]) k = blank; if (k !== last && k !== blank) ids.push(k); last = k; }
      return text(ids);
    };
  }
  const encoder = await open('encoder.int8.onnx'), decoder = await open('decoder.int8.onnx'), joiner = await open('joiner.int8.onnx');
  const predict = (id, h, c) => decoder.run({ targets: new ort.Tensor('int32', Int32Array.of(id), [1, 1]), target_length: new ort.Tensor('int32', Int32Array.of(1), [1]), 'states.1': h, 'states.2': c });
  return async (samples) => {
    const { data, frames } = await timed('features', () => features(samples));
    const e = await timed('model', () => encoder.run({ audio_signal: new ort.Tensor('float32', data, [1, MELS, frames]), length: new ort.Tensor('int64', BigInt64Array.of(BigInt(frames)), [1]) }));
    const [, width, steps] = e.outputs.dims, ids = [], zero = () => new ort.Tensor('float32', new Float32Array(640), [1, 1, 640]);
    const wordsAt = performance.now();
    let d = await predict(blank, zero(), zero());
    for (let t = 0; t < steps; t++) {
      const frame = new Float32Array(width);
      for (let i = 0; i < width; i++) frame[i] = e.outputs.data[i * steps + t];
      const input = new ort.Tensor('float32', frame, [1, width, 1]);
      for (let n = 0; n < 10; n++) {
        const j = await joiner.run({ encoder_outputs: input, decoder_outputs: d.outputs });
        const k = largest(j.outputs.data, 0, j.outputs.data.length);
        if (k === blank) break;
        ids.push(k);
        d = await predict(k, d.states, d.states_c);
      }
    }
    spent.words += performance.now() - wordsAt;
    return text(ids);
  };
}

/** Live speech: where to cut what has been said so far, or 0 to keep waiting. Cuts in a real pause when there is one. */
export function nextCut(samples, { least = 6, most = 12 } = {}) {
  const seconds = samples.length / RATE;
  if (seconds < least + 0.8) return 0;
  const step = RATE / 50, n = Math.floor(Math.min(samples.length, most * RATE) / step), loud = new Float32Array(n);
  for (let i = 0; i < n; i++) { let s = 0; for (let j = 0; j < step; j++) s += samples[i * step + j] ** 2; loud[i] = Math.sqrt(s / step); }
  const usual = Float32Array.from(loud).sort()[Math.floor(n * 0.7)], from = least * 50;
  let best = 0, quiet = 0, end = 0; // the longest pause after `least` seconds
  for (let i = from, run = 0; i < n - 5; i++) { run = loud[i] < usual * 0.2 ? run + 1 : 0; if (run > quiet) { quiet = run; end = i; } }
  if (quiet >= 12) best = end - Math.floor(quiet / 2); // at least a quarter of a second
  else if (seconds >= most) { best = from; let low = Infinity; for (let i = from; i < n - 7; i++) { let s = 0; for (let j = i - 7; j <= i + 7; j++) s += loud[j]; if (s < low) { low = s; best = i; } } }
  return best * step;
}
