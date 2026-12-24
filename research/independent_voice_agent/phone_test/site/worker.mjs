import { load, cut, spent } from './engine.mjs';
let listen = null;

// A fixed amount of plain arithmetic: shows whether the phone itself is slowed down, e.g. by Low Power Mode
function speedOfJavaScript() {
  const at = performance.now();
  let x = 1.1;
  for (let i = 0; i < 2e7; i++) x = (x * 1.0000001 + i) % 1000;
  return Math.round(performance.now() - at) + (x < 0 ? 1 : 0);
}

async function download(path, from, to) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`Could not get ${path} (${r.status})`);
  const size = +r.headers.get('content-length'), out = new Uint8Array(size), reader = r.body.getReader();
  let at = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    out.set(value, at); at += value.length;
    postMessage({ progress: from + ((to - from) * at) / size });
  }
  return out;
}

onmessage = async ({ data: m }) => {
  try {
    if (m.load) {
      const big = m.load !== 'ta' ? 'model.int8.onnx' : 'encoder.int8.onnx', at = performance.now();
      listen = await load(m.load, (p) => (p.endsWith(big) ? download(p, 0, 0.95) : download(p, 0.95, 1)));
      await listen(new Float32Array(16000)); // first run is slow; get it over with
      postMessage({ ready: true, ms: performance.now() - at });
    } else {
      const at = performance.now(), texts = [], pieces = cut(m.samples, 12), pieceMs = [];
      for (const k in spent) spent[k] = 0;
      const plain = speedOfJavaScript();
      for (const [i, [a, b]] of pieces.entries()) {
        const began = performance.now();
        texts.push(await listen(m.samples.subarray(a, b)));
        pieceMs.push(Math.round(performance.now() - began));
        postMessage({ part: texts.join(' '), done: (i + 1) / pieces.length });
      }
      postMessage({ result: texts.join(' '), ms: performance.now() - at, details: { ...spent, pieceMs, plainJsMs: plain } });
    }
  } catch (e) { postMessage({ error: String(e?.message ?? e) }); }
};
