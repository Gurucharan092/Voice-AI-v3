// Checks the on-device fallback (src/lib/edge: transcript normaliser, rules parser, NEWS2, ESI,
// read-back, 2G packet) against shared/edge_vectors.json, which backend/scripts/make_edge_vectors.py
// writes from the Python code. Run: npm run test:edge
import { build } from 'esbuild';
import { readFileSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { isDeepStrictEqual } from 'node:util';

const here = dirname(fileURLToPath(import.meta.url));
const out = await build({
  stdin: {
    contents: `export * from './src/lib/edge/index.ts'; export { encodeSmsPacket } from './src/lib/sms.ts';`,
    resolveDir: join(here, '..'),
    loader: 'ts',
  },
  bundle: true,
  format: 'esm',
  platform: 'neutral',
  write: false,
});
const tmp = join(mkdtempSync(join(tmpdir(), 'gh-edge-')), 'edge.mjs');
writeFileSync(tmp, out.outputFiles[0].text);
const edge = await import(pathToFileURL(tmp).href);

const vectors = JSON.parse(readFileSync(join(here, '..', '..', 'shared', 'edge_vectors.json'), 'utf8'));
let failed = 0;
const fail = (v, what, expected, got) => {
  failed += 1;
  console.error(`FAIL ${v.name}: ${what}\n  transcript ${v.transcript}\n  expected   ${JSON.stringify(expected)}\n  got        ${JSON.stringify(got)}`);
};
for (const v of vectors) {
  const before = failed;
  const normalized = edge.normalizeTranscript(v.transcript);
  if (normalized !== v.normalized) { fail(v, 'normalized', v.normalized, normalized); continue; }
  const { atmist, flags } = edge.extractOnDevice(v.transcript);
  if (!isDeepStrictEqual(atmist, v.atmist)) { fail(v, 'atmist', v.atmist, atmist); continue; }
  if (!isDeepStrictEqual(flags, v.flags)) fail(v, 'flags', v.flags, flags);
  const news2 = edge.computeNews2(atmist.vitals);
  if (!isDeepStrictEqual(news2, v.news2)) fail(v, 'news2', v.news2, news2);
  const esi = edge.computeEsi(atmist, news2);
  if (!isDeepStrictEqual(esi, v.esi)) fail(v, 'esi', v.esi, esi);
  const rb = edge.buildReadback(atmist);
  if (!isDeepStrictEqual(rb, v.readback)) fail(v, 'readback', v.readback, rb);
  const packet = edge.encodeSmsPacket(atmist, esi.level, v.case_id);
  if (packet !== v.packet) fail(v, 'packet', v.packet, packet);
  if (failed === before) console.log(`ok   ${v.name}`);
}
if (failed) {
  console.error(`${failed} check(s) failed across ${vectors.length} transcripts`);
  process.exit(1);
}
console.log(`All ${vectors.length} transcripts: the phone reads, scores and packs them exactly like the server.`);
