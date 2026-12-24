// Replays the phone page's list filling (details() in site/index.html) on every saved phone try: what is filled green, what is a question.
// node phone_test/replay_lists.mjs /tmp/replay.json   (the json comes from the rules run on each try)
import fs from 'fs';
const site = new URL('./site/', import.meta.url).pathname, html = fs.readFileSync(site + 'index.html', 'utf8');
const grab = (a, b) => html.slice(html.indexOf(a), html.indexOf(b, html.indexOf(a)));
const { makePicker } = await import(site + 'picker.mjs');
const picker = makePicker(JSON.parse(fs.readFileSync(site + 'picker.json')));
const env = new Function(grab('const CHOICES = {', 'let parts2') + grab('const NOT_GIVEN_NAME', 'const same') + '\nreturn { CHOICES, SINGLE, GUARDED, NOT_GIVEN_NAME };')();
const { CHOICES, SINGLE, GUARDED, NOT_GIVEN_NAME } = env; // GUARDED now includes symptoms
let wrongGreen = 0, rightGreen = 0, yellow = 0, missed = 0;
for (const r of JSON.parse(fs.readFileSync(process.argv[2]))) {
  const fields = r.fields, notes = r.notes, out = [];
  for (const [name, list] of Object.entries(CHOICES)) {
    const picked = [];
    for (const h of fields[name].options.map(String)) { const c = list.find(([, re]) => re.test(h)); picked.push(c ? c[0] : h); }
    if (name === 'vitals.consciousness') for (const [l, re] of list) if (re.test(r.texts.join(' ')) && !picked.includes(l)) picked.push(l);
    const field = name === 'vitals.consciousness' ? 'consciousness' : name, denied = (item) => notes.some((n) => /NOT given/.test(n) && n.toLowerCase().includes(NOT_GIVEN_NAME[item] || '\u0000'));
    const label = (h) => (list.find(([, re]) => re.test(h)) || [h])[0], saidNot = (fields[name].denied || []).map(label), extras = [], conflict = [];
    for (const item of picker(r.texts.join(' ')).ticks[field] || []) {
      if (picked.includes(item) || (name === 'interventions' && denied(item)) || (SINGLE.has(name) && picked.length)) continue;
      if (saidNot.includes(item)) { conflict.push(item); continue; }
      picked.push(item); extras.push(item);
    }
    const f = fields[name]; f.suggested = [...new Set(picked)].slice(0, SINGLE.has(name) ? 1 : 99);
    if (f.suggested.length && /^Not heard/.test(f.note || '')) Object.assign(f, { ask: false, note: '' });
    if (GUARDED.has(name) && extras.length) Object.assign(f, { ask: true, note: f.note || `Guessed: ${extras.join(', ')}` });
    if (conflict.length) Object.assign(f, { ask: true, note: `Said as NOT present: ${conflict.join(', ')}` });
    if (SINGLE.has(name) && picked.length > 1) f.note ||= 'also heard';
    const truth = (r.decided[name] || []).map(String), green = !f.ask && !f.note && f.suggested.length;
    if (green) { const bad = f.suggested.filter((x) => !truth.includes(x)); const miss = truth.filter((x) => !f.suggested.includes(x)); if (bad.length) wrongGreen++; else rightGreen++; if (bad.length || miss.length) out.push(`${name}: GREEN ${JSON.stringify(f.suggested)} tapped ${JSON.stringify(truth)}`); }
    else { yellow += f.suggested.length || f.ask ? 1 : 0; if (truth.length && !f.ask && !f.suggested.length) missed++; if (f.ask || f.suggested.length) out.push(`${name}: yellow ${JSON.stringify(f.suggested)} (${f.note}) tapped ${JSON.stringify(truth)}`); }
  }
  console.log(`== ${r.file} ${r.lang}\n  ` + out.join('\n  '));
}
console.log({ rightGreen, wrongGreen, yellow, missed });
