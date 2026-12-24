// What the phone page fills by itself, and what it asks, for each list detail. The same rules as details() in
// phone_test/site/index.html (the word lists are read from that file, so the two cannot drift apart in wording).
// node test_set/phone_logic.mjs in.json out.json   in: [{id, texts, fields, notes}]  out: {id: {field: {filled, suggested, ask}}}
import fs from 'fs';
import path from 'path';
const site = path.join(path.dirname(new URL(import.meta.url).pathname), '../phone_test/site/'), html = fs.readFileSync(site + 'index.html', 'utf8');
const grab = (a, b) => html.slice(html.indexOf(a), html.indexOf(b, html.indexOf(a)));
const { makePicker } = await import(site + 'picker.mjs');
const picker = makePicker(JSON.parse(fs.readFileSync(site + 'picker.json')));
const { CHOICES, SINGLE, GUARDED, GUESS_ASKS, NOT_GIVEN_NAME, heardChief } = new Function(grab('const CHOICES = {', 'let parts2') + grab('const NOT_GIVEN_NAME', 'const same') + '\nreturn { CHOICES, SINGLE, GUARDED, GUESS_ASKS, NOT_GIVEN_NAME, heardChief };')();
const [inFile, outFile] = process.argv.slice(2), out = {};
for (const r of JSON.parse(fs.readFileSync(inFile, 'utf8'))) {
  const fields = r.fields, notes = r.notes, texts = r.texts, res = (out[r.id] = {});
  for (const [name, list] of Object.entries(CHOICES)) {
    const picked = [];
    for (const h of fields[name].options.map(String)) { const c = list.find(([, re]) => re.test(h)); if (c) picked.push(c[0]); else if (!(GUARDED.has(name) && name !== 'allergies')) picked.push(h); }
    if (name === 'vitals.consciousness') for (const [l, re] of list) if (re.test(texts.join(' ')) && !picked.includes(l)) picked.push(l);
    const field = name === 'vitals.consciousness' ? 'consciousness' : name, denied = (item) => notes.some((n) => /NOT given/.test(n) && n.toLowerCase().includes(NOT_GIVEN_NAME[item] || '\u0000'));
    const label = (h) => (list.find(([, re]) => re.test(h)) || [h])[0], saidNot = (fields[name].denied || []).map(label), extras = [], conflict = [];
    for (const item of picker(texts.join(' ')).ticks[field] || []) {
      if (picked.includes(item) || (name === 'interventions' && denied(item)) || (SINGLE.has(name) && picked.length)) continue;
      if (saidNot.includes(item)) { conflict.push(item); continue; }
      picked.push(item); extras.push(item);
    }
    const f = { ...fields[name] }; f.suggested = [...new Set(picked)].slice(0, SINGLE.has(name) ? 1 : 99);
    if (f.suggested.length && /^Not heard/.test(f.note || '')) Object.assign(f, { ask: false, note: '' });
    if (name === 'chief_complaint') extras.splice(0, extras.length, ...extras.filter((x) => !heardChief(x, f.words || [])));
    if (GUESS_ASKS.has(name) && extras.length) Object.assign(f, { ask: true, note: f.note || 'guessed' });
    if (conflict.length) Object.assign(f, { ask: true, note: 'said as not present' });
    if (SINGLE.has(name) && new Set(picked).size > 1) f.note ||= 'also heard';
    const green = !f.ask && !f.note && f.suggested.length > 0;
    res[name] = { filled: green ? f.suggested : null, suggested: f.suggested, ask: !green && (f.ask || f.suggested.length > 0 || !!f.note) };
  }
}
fs.writeFileSync(outFile, JSON.stringify(out));
