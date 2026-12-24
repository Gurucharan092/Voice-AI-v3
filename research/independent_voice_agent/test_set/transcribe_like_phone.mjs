// Hears test recordings the way the phone page does: the same speech engine (phone_test/site/engine.mjs),
// a "first" listen cut at pauses like live speech, and a "second" listen cut into pieces of at most 20 s.
// node test_set/transcribe_like_phone.mjs <language> <out.json> <file.wav>...   (16 kHz mono 16-bit wav)
import fs from 'fs';
import path from 'path';
const here = path.dirname(new URL(import.meta.url).pathname), site = path.join(here, '../phone_test/site/'), models = path.join(here, '../models/');
const { load, cut, nextCut } = await import(site + 'engine.mjs');
const [language, outFile, ...files] = process.argv.slice(2);
// "hi-only": the Hindi-only model (same kind as the Telugu one), run through the engine's Telugu (CTC) branch, for comparison
const folderOf = (l) => (language === 'hi-only' ? 'hi-only' : l);
const get = async (p) => new Uint8Array(fs.readFileSync(p.replace(/^models\/(\w+)\//, (_, l) => (l === 'en' ? `${models}parakeet-en/` : `${models}indicconformer-${folderOf(l)}/`))));
const read = (f) => { const b = fs.readFileSync(f), at = b.indexOf('data') + 8; return Float32Array.from(new Int16Array(b.buffer, b.byteOffset + at, Math.floor((b.length - at) / 2)), (x) => x / 32768); };
const listen = await load(language === 'hi-only' ? 'te' : language, get, 1);
const out = fs.existsSync(outFile) ? JSON.parse(fs.readFileSync(outFile, 'utf8')) : {};
const stopAt = Date.now() + 150000; // calls end after 3 minutes: stop in time, run again to go on
for (const f of files) {
  const name = path.basename(f).replace(/\.wav$/, '');
  if (out[name] || Date.now() > stopAt) continue;
  const a = read(f), began = Date.now();
  const first = [];
  for (let from = 0; from < a.length;) { const waiting = a.subarray(from), at = nextCut(waiting) || waiting.length; if (at > 4800) first.push(await listen(waiting.slice(0, at))); from += at; }
  const second = [];
  for (const [x, y] of cut(a, 20)) if (y - x > 4800) second.push(await listen(a.slice(x, y)));
  out[name] = { first: first.filter(Boolean).join(' '), second: second.filter(Boolean).join(' '), audio_sec: +(a.length / 16000).toFixed(1) };
  console.log(name, out[name].audio_sec + 's audio,', ((Date.now() - began) / 1000).toFixed(1) + 's');
  fs.writeFileSync(outFile, JSON.stringify(out, null, 1));
}
process.exit(0);
