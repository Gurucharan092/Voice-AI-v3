import fs from 'fs';
import { makePicker } from '../phone_test/site/picker.mjs';
const pick = makePicker(JSON.parse(fs.readFileSync(new URL('../phone_test/site/picker.json', import.meta.url))));
const ans = ['penicillin', 'allergic to penicillin', 'no allergies', 'பெனிசிலின் அலர்ஜி', 'அலர்ஜி எதுவும் இல்லை', 'पेनिसिलिन से एलर्जी', 'कोई एलर्जी नहीं', 'పెన్సిలిన్ అలర్జీ', 'అలర్జీ ఏమీ లేదు',
 'oxygen and IV line', 'ஆக்சிஜன் கொடுத்தோம்', 'ஐவி லைன் போட்டோம்', 'ऑक्सीजन और आईवी लाइन', 'ఆక్సిజన్ ఇచ్చాం', 'drowsy, opens eyes to voice', 'கூப்பிட்டா கண் திறக்கிறார்', 'आवाज़ देने पर आंख खोलता है', 'పిలిస్తే కళ్లు తెరుస్తున్నాడు', 'diabetes and high BP', 'சுகர் பிபி இருக்கு', 'शुगर और बीपी है', 'షుగర్ బీపీ ఉంది'];
for (const a of ans) { const t = pick(a).ticks; console.log(a, '=>', JSON.stringify(Object.fromEntries(Object.entries(t).filter(([, v]) => v.length)))); }
