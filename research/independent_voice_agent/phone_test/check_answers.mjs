// Checks the phone page's answer filling (applyAnswer) with the list picker, without a browser: node phone_test/check_answers.mjs "$PWD/phone_test/site"
import fs from 'fs';
const site = process.argv[2], html = fs.readFileSync(site + '/index.html', 'utf8');
const grab = (start, end) => { const a = html.indexOf(start); const b = html.indexOf(end, a); if (a < 0 || b < 0) throw new Error('missing ' + start); return html.slice(a, b); };
const code = [grab('const CHOICES = {', 'let parts2'), grab('const SEX = [', 'const asked'), grab('const LABEL_OF', 'async function askAll'), grab('const NOT_GIVEN_NAME', 'const same')].join('\n');
const { makePicker } = await import(site + '/picker.mjs');
const picker = makePicker(JSON.parse(fs.readFileSync(site + '/picker.json')));
const api = new Function('picker', 'let read, decided, answered, auto;' + code + '\nreturn { applyAnswer, init: () => { read = {}; decided = {}; answered = new Map(); auto = new Set(); return { read, decided, answered }; } };')(picker);
const cases = [['allergies', 'பெனிசிலின் அலர்ஜி', {}], ['allergies', 'अलर्जी किसी दवा से नहीं', {}], ['allergies', 'అలర్జీ ఏమీ లేదు', {}], ['allergies', 'no allergies', {}],
 ['vitals.consciousness', 'கூப்பிட்டா கண் திறக்கிறார்', {}], ['vitals.consciousness', 'होश में है बात कर रहा है', {}], ['vitals.consciousness', 'పిలిస్తే కళ్లు తెరుస్తున్నాడు', {}], ['vitals.consciousness', 'alert and talking', {}],
 ['medical_history', 'சுகர் பிபி இருக்கு', {}], ['medical_history', 'कोई पुरानी बीमारी नहीं', {}], ['medical_history', 'షుగర్ బీపీ ఉంది', {}], ['medical_history', 'diabetes and high blood pressure', {}],
 ['patient.sex', 'பெண்', {}], ['patient.sex', 'पुरुष', {}], ['patient.sex', 'మగ', {}], ['patient.sex', 'male', {}],
 ['interventions', 'ஆக்சிஜன் கொடுத்தோம்', { given: ['oxygen'], not_given: [] }], ['interventions', 'oxygen given no aspirin', { given: ['oxygen'], not_given: ['aspirin'] }],
 ['vitals.consciousness', 'கான்புஷன் ஆ பேசுறாங்க', {}], ['vitals.consciousness', 'नल्ला', {}], ['vitals.pulse', '120', { options: [120], ask: false, note: '' }], ['vitals.pulse', '120 no 130', { options: [130], ask: false, note: 'Corrected while speaking, from 120.' }]];
for (const [name, text, res] of cases) {
  const s = api.init(); s.read[name] = { options: [], suggested: [], note: '', ask: true };
  api.applyAnswer(name, text, res);
  console.log(name.padEnd(22), text.padEnd(32), '=>', s.decided[name] !== undefined ? 'FILLED ' + JSON.stringify(s.decided[name]) : 'YELLOW ' + s.read[name].note);
}
