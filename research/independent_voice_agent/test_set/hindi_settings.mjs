// Step 4: Hindi listening settings, measured on real Hindi recordings. The Hindi model is the 22-language file with its output kept to
// Hindi's word pieces; a piece of sound is written as "nothing" (blank) whenever blank beats the best Hindi piece. This tries letting
// Hindi win more often (margin), and different ways of cutting the sound. Nothing on the phone page changes.
// node test_set/hindi_settings.mjs out.json file.wav...
import fs from 'fs';
import path from 'path';
const here = path.dirname(new URL(import.meta.url).pathname), site = path.join(here, '../phone_test/site/');
const ort = await import(site + 'ort.wasm.min.mjs'), { features, cut, nextCut } = await import(site + 'engine.mjs');
const folder = path.join(here, '../models/indicconformer-hi/');
ort.env.wasm.numThreads = 1;
const model = await ort.InferenceSession.create(new Uint8Array(fs.readFileSync(folder + 'model.int8.onnx')), { executionProviders: ['wasm'], graphOptimizationLevel: 'all' });
const tokens = fs.readFileSync(folder + 'tokens.txt', 'utf8').split('\n').filter(Boolean).map((l) => l.slice(0, l.lastIndexOf(' ')));
const blank = tokens.length - 1, from = 6 * 256, MARGINS = [0, 1, 2, 4];
const read = (f) => { const b = fs.readFileSync(f), at = b.indexOf('data') + 8; return Float32Array.from(new Int16Array(b.buffer, b.byteOffset + at, Math.floor((b.length - at) / 2)), (x) => x / 32768); };
async function logprobs(samples) {
  const { data, frames } = features(samples);
  const r = await model.run({ processed_signal: new ort.Tensor('float32', data, [1, 80, frames]), processed_signal_length: new ort.Tensor('int64', BigInt64Array.of(BigInt(frames)), [1]) });
  return r.log_probs;
}
function decode(p, margin) {
  const size = p.dims[2], ids = [];
  for (let t = 0, last = -1; t < p.dims[1]; t++) {
    let k = from, best = -Infinity;
    for (let i = from; i < from + 256; i++) if (p.data[t * size + i] > best) { best = p.data[t * size + i]; k = i; }
    if (p.data[t * size + blank] >= best + margin) k = blank;
    if (k !== last && k !== blank) ids.push(k);
    last = k;
  }
  return ids.map((i) => tokens[i]).join('').replace(/▁/g, ' ').trim();
}
const [outFile, ...files] = process.argv.slice(2), out = fs.existsSync(outFile) ? JSON.parse(fs.readFileSync(outFile, 'utf8')) : {};
const stopAt = Date.now() + 150000; // calls end after 3 minutes: stop in time, run again to go on
for (const f of files) {
  const name = path.basename(f).replace(/\.wav$/, '');
  if (out[name] || Date.now() > stopAt) continue;
  const a = read(f);
  const live = []; for (let s = 0; s < a.length;) { const w = a.subarray(s), at = nextCut(w) || w.length; if (at > 4800) live.push([s, s + at]); s += at; }
  const schemes = { first: live, second20: cut(a, 20).filter(([x, y]) => y - x > 4800), second12: cut(a, 12).filter(([x, y]) => y - x > 4800) };
  out[name] = {};
  for (const [scheme, pieces] of Object.entries(schemes)) {
    const probs = []; for (const [x, y] of pieces) probs.push(await logprobs(a.slice(x, y)));
    for (const m of MARGINS) out[name][`${scheme}_m${m}`] = probs.map((p) => decode(p, m)).filter(Boolean).join(' ');
  }
  console.log(name, 'done'); fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
}
process.exit(0);
