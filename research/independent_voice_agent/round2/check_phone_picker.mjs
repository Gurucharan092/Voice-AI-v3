// The phone's picker must tick exactly what the Mac test ticked: node round2/check_phone_picker.mjs
import fs from 'fs';
import { makePicker } from '../phone_test/site/picker.mjs';
const pick = makePicker(JSON.parse(fs.readFileSync(new URL('../phone_test/site/picker.json', import.meta.url))));
const cases = JSON.parse(fs.readFileSync(new URL('../llm_test/cases_all.json', import.meta.url))).cases;
const mac = JSON.parse(fs.readFileSync(new URL('../llm_test/results/picker_small_latest.json', import.meta.url))).answers;
let same = 0, worst = 0;
cases.forEach((c, k) => {
  const { ticks, probs } = pick(c.text);
  worst = Math.max(worst, ...probs.map((q, j) => Math.abs(q - mac[k].probs[j])));
  if (JSON.stringify(ticks) === JSON.stringify(mac[k].ticks)) same++; else console.log('DIFFERENT', c.id, JSON.stringify(ticks), JSON.stringify(mac[k].ticks));
});
const t0 = performance.now(); for (const c of cases) pick(c.text);
console.log(`${same} of ${cases.length} the same as the Mac test; largest probability difference ${worst.toExponential(1)}; ${((performance.now() - t0) / cases.length).toFixed(1)} ms per handover`);
