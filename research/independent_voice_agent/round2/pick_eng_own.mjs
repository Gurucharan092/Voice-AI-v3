import fs from 'fs';
import { makePicker } from '../phone_test/site/picker.mjs';
const pick = makePicker(JSON.parse(fs.readFileSync(new URL('../phone_test/site/picker.json', import.meta.url))));
const tx = JSON.parse(fs.readFileSync(new URL('../test_results/parakeet/english_own_2026-12-22.json', import.meta.url)));
for (const [k, v] of Object.entries(tx)) for (const m of ['ctc', 'tdt']) console.log(k, m, JSON.stringify(pick(v[m]).ticks));
