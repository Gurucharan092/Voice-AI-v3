import { loadPyodide } from './py/pyodide.mjs';
const ready = (async () => {
  const py = await loadPyodide({ indexURL: new URL('./py/', import.meta.url).href });
  const r = await fetch('rules.zip');
  if (!r.ok) throw new Error('rules.zip is missing');
  py.unpackArchive(await r.arrayBuffer(), 'zip', { extractDir: '/home/pyodide/rules' });
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide/rules'); import phone_rules");
  const read = py.globals.get('phone_rules').read_json, answer = py.globals.get('phone_rules').answer_json, confirm = py.globals.get('phone_rules').confirm_json;
  read('["பிபி நூத்தி பை எண்பது"]', 'ta');
  postMessage({ ready: true });
  return { read, answer, confirm };
})();
ready.catch((e) => postMessage({ error: String(e?.message ?? e) }));
onmessage = async ({ data: m }) => {
  try {
    const { read, answer, confirm } = await ready;
    if (m.confirm) postMessage({ id: m.id, result: JSON.parse(confirm(m.text, m.language)) }); // the reply to the read-back
    else if (m.answer) postMessage({ id: m.id, answer: m.answer, result: JSON.parse(answer(m.answer, m.text, m.language)) }); // one spoken answer to a question
    else postMessage({ id: m.id, ...JSON.parse(read(JSON.stringify(m.texts), m.language)) });
  } catch (e) { postMessage({ id: m.id, error: String(e?.message ?? e) }); }
};
