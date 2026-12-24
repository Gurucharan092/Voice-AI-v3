// Hears speech while it is being spoken, then hears all of it once more with other cuts.
import { load, cut, nextCut } from './engine.mjs';
let listen, threads, chunks = [], total = 0, from = 0, texts = [], stopped = false, running = false, session = 0, busyMs = 0, paused = false;
// One piece of sound at a time. A spoken answer to a question waits for at most the piece being heard now.
let lock = Promise.resolve();
const hear = (x) => { const p = lock.then(() => listen(x)); lock = p.catch(() => {}); return p; };

async function download(path, report) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`Could not get ${path} (${r.status})`);
  const total = +r.headers.get('content-length'), reader = r.body.getReader();
  if (!total) { // inside the app the size is not always given: collect the pieces, then join them
    const parts = []; let n = 0;
    for (;;) { const { done, value } = await reader.read(); if (done) break; parts.push(value); n += value.length; report?.(Math.min(0.95, n / 2e8)); }
    const out = new Uint8Array(n); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out;
  }
  const out = new Uint8Array(total);
  for (let at = 0; ;) { const { done, value } = await reader.read(); if (done) return out; out.set(value, at); at += value.length; report?.(at / out.length); }
}
function all() {
  if (chunks.length > 1) { const a = new Float32Array(total); let at = 0; for (const c of chunks) { a.set(c, at); at += c.length; } chunks = [a]; }
  return chunks[0] ?? new Float32Array(0);
}
async function pump() {
  if (running || !listen) return;
  running = true;
  const mine = session;
  try {
    while (mine === session) {
      const waiting = all().subarray(from), at = nextCut(waiting) || (stopped ? waiting.length : 0);
      if (at) {
        const piece = waiting.slice(0, at), began = performance.now();
        const text = piece.length > 4800 ? await hear(piece) : '';
        if (mine !== session) break;
        busyMs += performance.now() - began;
        from += at;
        if (text) texts.push(text);
        postMessage({ text: texts.join(' '), heardTo: from / 16000 });
      }
      if (stopped && from >= total) {
        postMessage({ first: texts.join(' '), busyMs });
        const again = [], second = performance.now(), samples = all();
        for (const [a, b] of total ? cut(samples, 20) : []) {
          while (paused && mine === session) await new Promise((r) => setTimeout(r, 100)); // the phone is asking questions: answers first
          if (b - a > 4800) again.push(await hear(samples.slice(a, b)));
          if (mine !== session) return;
          postMessage({ checked: b / samples.length });
        }
        postMessage({ second: again.filter(Boolean).join(' '), secondMs: performance.now() - second });
        break;
      }
      if (!at) break;
      await new Promise((r) => setTimeout(r)); // let new sound in
    }
  } catch (e) { postMessage({ error: String(e?.message ?? e) }); } finally { running = false; }
  if (mine !== session) pump();
}
onmessage = async ({ data: m }) => {
  if (m.load) {
    try {
      threads = m.threads || 1; // one core: what ran well on the Android phone. More cores hung there once.
      const big = m.load !== 'ta' ? 'model.int8.onnx' : 'encoder.int8.onnx';
      listen = await load(m.load, (p) => download(p, p.endsWith(big) ? (x) => postMessage({ progress: x * 0.9 }) : () => {}), threads);
      postMessage({ stage: 'Speech model: starting' });
      const began = performance.now();
      await listen(Float32Array.from({ length: 32000 }, (_, i) => Math.sin(i / 9) * 0.01));
      postMessage({ ready: true, threads, twoSecondsMs: Math.round(performance.now() - began) });
    } catch (e) { postMessage({ error: String(e?.message ?? e), loading: true }); }
  } else if (m.answer !== undefined) { // a spoken answer to one question, heard once
    (m.sound.length > 4800 ? hear(m.sound) : Promise.resolve('')).then((t) => postMessage({ answer: m.answer, answerText: t }), (e) => postMessage({ answer: m.answer, answerText: '', answerError: String(e?.message ?? e) }));
  } else if (m.pause !== undefined) { paused = m.pause;
  } else if (m.start) { paused = false; session++; chunks = []; total = 0; from = 0; texts = []; stopped = false; busyMs = 0; } else if (m.sound) { if (!stopped) { chunks.push(m.sound); total += m.sound.length; pump(); } } else if (m.stop) { stopped = true; pump(); }
};
