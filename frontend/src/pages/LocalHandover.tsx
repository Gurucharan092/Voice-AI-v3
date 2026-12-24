import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Mic, Send, Square, Upload } from 'lucide-react';
import { detectRecorderFormat } from '../lib/audio';
import { confirmDraft, localHealth, processHandover, sendDraft, takePassedRecording } from '../lib/localHandover';
import type { FieldResult, FieldValue, HandoverDraft } from '../lib/localHandover';

const SECTIONS: { title: string; fields: [key: string, label: string, unit?: string][] }[] = [
  { title: 'Age', fields: [['patient.age', 'Age', 'years'], ['patient.sex', 'Sex']] },
  { title: 'Time', fields: [['symptom_onset', 'Started'], ['eta_minutes', 'Arriving in', 'minutes']] },
  { title: 'Mechanism or complaint', fields: [['chief_complaint', 'Main problem']] },
  { title: 'Injuries and information', fields: [['symptoms', 'Symptoms'], ['medical_history', 'History'], ['allergies', 'Allergies']] },
  {
    title: 'Signs',
    fields: [
      ['vitals.blood_pressure', 'Blood pressure', 'mmHg'],
      ['vitals.pulse', 'Pulse', '/min'],
      ['vitals.respiratory_rate', 'Breathing rate', '/min'],
      ['vitals.spo2', 'SpO2', '%'],
      ['vitals.blood_glucose', 'Blood glucose', 'mg/dL'],
      ['vitals.temperature', 'Temperature'],
      ['vitals.consciousness', 'Consciousness'],
      ['vitals.gcs', 'GCS', 'out of 15'],
    ],
  },
  { title: 'Treatment', fields: [['interventions', 'Given']] },
];
const LISTS = new Set(['symptoms', 'medical_history', 'allergies', 'interventions']);
const MAX_RECORD_SEC = 180;
const EMPTY: FieldResult = { value: null, status: 'missing', corrected_from: [], alternatives: [], alternatives_heard: true, reason: null };

const show = (v: FieldValue | undefined): string =>
  v === null || v === undefined ? '' : Array.isArray(v) ? (v[0] === 'none' ? 'none known' : v.join(', ')) : String(v);
const isEmpty = (v: FieldValue) => v === null || v === '' || (Array.isArray(v) && v.length === 0);
const typed = (key: string, text: string): FieldValue => {
  const t = text.trim();
  if (!t) return null;
  return LISTS.has(key) ? t.split(',').map((x) => x.trim()).filter(Boolean) : t;
};

/** One-tap options for a doubtful field: the kept value, then other values that were heard. Never AI guesses. */
function choices(key: string, field: FieldResult): FieldValue[] {
  const f = field.alternatives_heard ? field : { ...field, alternatives: [] };
  if (!LISTS.has(key)) return [f.value, ...f.alternatives].filter((v) => !isEmpty(v));
  const kept = Array.isArray(f.value) ? f.value : [];
  const extra = f.alternatives.map(String);
  const all: FieldValue[] = [];
  // Several treatments or symptoms were heard: accepting all of them is usually right, so it comes first
  if (extra.length > 1) all.push([...kept, ...extra]);
  extra.forEach((x) => all.push([...kept, x]));
  if (kept.length) all.push(kept);
  return all;
}

function FieldRow({ name, label, unit, field, decision, locked, onDecide }: {
  name: string;
  label: string;
  unit?: string;
  field: FieldResult;
  decision: FieldValue | undefined;
  locked: boolean;
  onDecide: (value: FieldValue | undefined) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState('');
  const doubtful = field.status === 'uncertain' || field.status === 'conflicting';
  const decided = decision !== undefined;
  const shown = decided ? (isEmpty(decision) ? 'Unknown' : show(decision)) : show(field.value);
  // Typing slips happen: show what was heard beside a different number that was typed in
  const heard = LISTS.has(name) ? [] : choices(name, field);
  const differs = decided && !isEmpty(decision) && heard.length > 0 && !heard.some((h) => show(h).toLowerCase() === show(decision).toLowerCase());
  const openEditor = () => {
    setText(show(decided ? decision : field.value));
    setEditing(true);
  };
  const tone = doubtful && !decided
    ? 'border-amber-400/70 bg-amber-500/10'
    : decided ? 'border-emerald-500/50 bg-emerald-500/10' : 'border-slate-800 bg-slate-900';

  return (
    <li className={`rounded-xl border px-3 py-2.5 ${tone}`}>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-sm text-slate-400">{label}</span>
        {!locked && !editing && (!doubtful || decided) && (
          <button type="button" onClick={openEditor} aria-label={`Change ${label}`} className="min-h-[32px] px-2 text-sm text-sky-300 underline underline-offset-4">
            {field.status === 'missing' && !decided ? 'Add' : 'Change'}
          </button>
        )}
      </div>
      {(!doubtful || decided) && !editing && (
        <p className={`text-lg font-semibold ${shown && shown !== 'Unknown' ? 'text-slate-50' : 'text-slate-500'}`}>
          {shown || 'Not stated'}
          {shown && shown !== 'Unknown' && unit ? <span className="ml-1 text-sm font-normal text-slate-400">{unit}</span> : null}
        </p>
      )}
      {differs && !editing && (
        <p className="text-sm text-amber-200">You entered something else. Heard: {heard.map(show).join(' or ')}</p>
      )}
      {field.corrected_from.length > 0 && !decided && (
        <p className="text-sm text-slate-400">Corrected from {field.corrected_from.map(show).join(', ')}</p>
      )}
      {doubtful && !decided && !editing && (
        <>
          <p className="mt-1 text-sm text-amber-200">{field.reason}</p>
          {!field.alternatives_heard && field.alternatives.length > 0 && (
            <p className="mt-1 text-sm text-slate-400">AI guess, not heard: {field.alternatives.map(show).join(', ')}</p>
          )}
          <div className="mt-2 flex flex-wrap gap-2">
            {choices(name, field).map((c) => (
              <button key={show(c)} type="button" onClick={() => onDecide(c)} className="min-h-[44px] rounded-lg bg-amber-400 px-4 text-base font-bold text-slate-950">
                {show(c)}
              </button>
            ))}
            <button type="button" onClick={openEditor} className="min-h-[44px] rounded-lg border border-slate-600 px-4 text-base text-slate-200">
              Enter value
            </button>
            <button type="button" onClick={() => onDecide(null)} className="min-h-[44px] rounded-lg border border-slate-600 px-4 text-base text-slate-200">
              Unknown
            </button>
          </div>
        </>
      )}
      {editing && (
        <form
          className="mt-2 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            onDecide(typed(name, text));
            setEditing(false);
          }}
        >
          <input
            autoFocus
            aria-label={label}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={LISTS.has(name) ? 'Separate with commas' : name === 'vitals.blood_pressure' ? '120/80' : ''}
            className="min-h-[44px] w-full min-w-0 rounded-lg border border-slate-600 bg-slate-950 px-3 text-base text-slate-50"
          />
          <button type="submit" className="min-h-[44px] rounded-lg bg-sky-400 px-4 font-bold text-slate-950">Save</button>
          <button type="button" onClick={() => setEditing(false)} className="min-h-[44px] px-2 text-slate-300">Cancel</button>
        </form>
      )}
    </li>
  );
}

export default function LocalHandoverPage() {
  const [stage, setStage] = useState<'start' | 'recording' | 'working' | 'review' | 'confirmed' | 'sent'>('start');
  const [language, setLanguage] = useState('');
  const [seconds, setSeconds] = useState(0);
  const [draft, setDraft] = useState<HandoverDraft | null>(null);
  const [decisions, setDecisions] = useState<Record<string, FieldValue>>({});
  const [warningsChecked, setWarningsChecked] = useState(false);
  const [audioUrl, setAudioUrl] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [reason, setReason] = useState(''); // why the main EMT screen passed the recording here
  const [recording, setRecording] = useState<{ audio: Blob; name: string } | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);

  useEffect(() => {
    localHealth()
      .then((h) => setProblem([h.asr, h.llm].filter((x) => !x.available).map((x) => x.detail).join(' ')))
      .catch((e: Error) => setProblem(e.message));
  }, []);
  useEffect(() => {
    if (stage !== 'recording' && stage !== 'working') return undefined;
    setSeconds(0);
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [stage]);
  useEffect(() => {
    if (stage === 'recording' && seconds >= MAX_RECORD_SEC) recorder.current?.stop();
  }, [stage, seconds]);
  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl); }, [audioUrl]);
  useEffect(() => () => recorder.current?.stream.getTracks().forEach((t) => t.stop()), []);

  const run = async (audio: Blob, name: string, spoken = language) => {
    setError('');
    setStage('working');
    setRecording({ audio, name }); // kept, so that a failure never costs the paramedic the recording
    setAudioUrl(URL.createObjectURL(audio));
    try {
      setDraft(await processHandover(audio, name, spoken));
      setDecisions({});
      setWarningsChecked(false);
      setStage('review');
    } catch (e) {
      setError((e as Error).message);
      setStage('start');
    }
  };

  useEffect(() => {
    const passed = takePassedRecording();
    if (!passed) return;
    setReason(passed.reason);
    void run(passed.audio, passed.name);
    // Once, on opening
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const record = async () => {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const { mimeType, extension } = detectRecorderFormat();
      const rec = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        void run(new Blob(chunks, { type: rec.mimeType }), `handover.${extension.replace(/^\./, '')}`);
      };
      recorder.current = rec;
      rec.start();
      setStage('recording');
    } catch {
      setError('The microphone could not be used. Allow it in the browser, or choose a recording instead.');
    }
  };

  const act = async (work: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try {
      await work();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const undecided = draft ? draft.needs_review.filter((f) => !(f in decisions)) : [];
  const needsListening = Boolean(draft?.warnings.length) && !warningsChecked;
  const locked = stage === 'confirmed' || stage === 'sent';

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <div className="mx-auto max-w-xl px-4 pb-40 pt-4">
        <header className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <h1 className="text-xl font-bold text-amber-400">Local handover</h1>
            <p className="text-sm text-slate-400">Runs on this computer only</p>
          </div>
          {import.meta.env.VITE_LOCAL_ONLY !== '1' && (
            <Link to="/emt" state={stage === 'sent' && draft?.case_id ? { caseId: draft.case_id } : null} className="text-sm text-sky-300 underline underline-offset-4">Main EMT screen</Link>
          )}
        </header>

        {reason && !locked && (
          <p role="status" className="mt-4 rounded-xl border border-amber-400/60 bg-amber-500/10 p-3 text-base text-amber-100">
            {reason}. Local AI is using the same recording. Nothing is sent until you confirm.
          </p>
        )}

        {problem && stage === 'start' && (
          <p role="status" className="mt-4 rounded-xl border border-amber-400/60 bg-amber-500/10 p-3 text-sm text-amber-100">{problem}</p>
        )}
        {error && <p role="alert" className="mt-4 rounded-xl border border-red-400/70 bg-red-500/15 p-3 text-base text-red-100">{error}</p>}

        {(stage === 'start' || stage === 'recording') && (
          <main className="mt-8 flex flex-col items-center gap-6">
            <button
              type="button"
              onClick={() => (stage === 'recording' ? recorder.current?.stop() : void record())}
              className={`flex h-48 w-48 flex-col items-center justify-center gap-2 rounded-full text-xl font-bold ${stage === 'recording' ? 'bg-red-500 text-white' : 'bg-amber-400 text-slate-950'}`}
            >
              {stage === 'recording' ? <Square className="h-12 w-12" aria-hidden /> : <Mic className="h-12 w-12" aria-hidden />}
              {stage === 'recording' ? `Stop (${seconds} s)` : 'Record'}
            </button>
            {stage === 'start' && (
              <>
                {recording && error && (
                  <div className="flex w-full flex-col items-center gap-3">
                    <audio controls src={audioUrl} className="w-full" aria-label="Last recording" />
                    <button type="button" onClick={() => void run(recording.audio, recording.name)} className="min-h-[48px] rounded-lg bg-sky-400 px-5 text-base font-bold text-slate-950">
                      Try this recording again
                    </button>
                  </div>
                )}
                <label className="flex items-center gap-3 text-base">
                  Language
                  <select value={language} onChange={(e) => setLanguage(e.target.value)} className="min-h-[44px] rounded-lg border border-slate-600 bg-slate-900 px-3">
                    <option value="">Detect</option>
                    <option value="en">English</option>
                    <option value="hi">Hindi</option>
                    <option value="ta">Tamil</option>
                  </select>
                </label>
                <label className="flex min-h-[44px] cursor-pointer items-center gap-2 rounded-lg border border-slate-600 px-4 focus-within:ring-2 focus-within:ring-sky-300">
                  <Upload className="h-5 w-5" aria-hidden /> Choose a recording
                  <input type="file" accept="audio/*,.m4a,.webm" className="sr-only" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void run(f, f.name); }} />
                </label>
              </>
            )}
          </main>
        )}

        {stage === 'working' && (
          <main role="status" className="mt-24 text-center">
            <p className="text-2xl font-bold">Preparing the report</p>
            <p className="mt-2 text-slate-400">{seconds} s. English usually takes about 20 s, Hindi and Tamil about a minute or two.</p>
          </main>
        )}

        {draft && (stage === 'review' || locked) && (
          <main className="mt-5 space-y-6">
            {stage === 'review' && (
              <p className="text-lg">
                {undecided.length ? <><strong className="text-amber-300">{undecided.length} to decide.</strong> Everything else is below: check it too.</> : 'Check every value before you confirm.'}
              </p>
            )}
            {locked && (
              <p className="flex items-center gap-2 text-lg font-bold text-emerald-300">
                <CheckCircle2 className="h-6 w-6 shrink-0" aria-hidden />
                {stage === 'sent' ? `Sent to the hospital as ${draft.case_id}` : 'Confirmed. Not sent yet.'}
              </p>
            )}
            {draft.extraction_error && (
              <p className="rounded-xl border border-amber-400/60 bg-amber-500/10 p-3 text-sm text-amber-100">The language model did not answer, so only numbers were filled in. {draft.extraction_error}</p>
            )}
            {draft.warnings.length > 0 && !locked && (
              <section className="rounded-xl border border-red-400/70 bg-red-500/15 p-3">
                <h2 className="flex items-center gap-2 font-bold text-red-100"><AlertTriangle className="h-5 w-5" aria-hidden /> Parts were not heard clearly</h2>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-red-100">{draft.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
                <label className="mt-3 flex min-h-[44px] items-center gap-3 text-base">
                  <input type="checkbox" checked={warningsChecked} onChange={(e) => setWarningsChecked(e.target.checked)} className="h-6 w-6" />
                  I listened and filled in what was missing
                </label>
              </section>
            )}
            <section>
              <audio controls src={audioUrl} className="w-full" aria-label="Recording" />
              <details className="mt-2">
                <summary className="min-h-[32px] cursor-pointer text-sm text-sky-300">What was heard</summary>
                <p className="mt-2 whitespace-pre-wrap rounded-xl bg-slate-900 p-3 text-base leading-relaxed">{draft.transcript.text}</p>
                {draft.transcript.english_text && (
                  <div className="mt-2 rounded-xl bg-slate-900 p-3">
                    <p className="text-sm text-slate-400">Second listen, in English. It can be wrong.</p>
                    <p className="mt-1 text-base leading-relaxed">{draft.transcript.english_text}</p>
                  </div>
                )}
                {stage === 'review' && recording && (
                  <label className="mt-2 flex items-center gap-3 text-sm text-slate-300">
                    Wrong language? Listen again as
                    <select value={draft.transcript.language} onChange={(e) => { setLanguage(e.target.value); void run(recording.audio, recording.name, e.target.value); }} className="min-h-[44px] rounded-lg border border-slate-600 bg-slate-900 px-3">
                      <option value="en">English</option>
                      <option value="hi">Hindi</option>
                      <option value="ta">Tamil</option>
                    </select>
                  </label>
                )}
              </details>
              {draft.notes.length > 0 && !locked && <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-300">{draft.notes.map((n) => <li key={n}>{n}</li>)}</ul>}
            </section>
            {SECTIONS.map((s) => (
              <section key={s.title} aria-label={s.title}>
                <h2 className="mb-2 text-base font-bold text-slate-200">{s.title}</h2>
                <ul className="space-y-2">
                  {s.fields.map(([key, label, unit]) => (
                    <FieldRow
                      key={`${draft.id}-${key}`}
                      name={key}
                      label={label}
                      unit={unit}
                      field={draft.fields[key] ?? EMPTY}
                      decision={locked ? undefined : decisions[key]}
                      locked={locked}
                      onDecide={(v) => setDecisions((d) => ({ ...d, [key]: v as FieldValue }))}
                    />
                  ))}
                </ul>
              </section>
            ))}
          </main>
        )}
      </div>

      {draft && (stage === 'review' || locked) && (
        <div className="fixed inset-x-0 bottom-0 border-t border-slate-800 bg-slate-950/95 p-4">
          <div className="mx-auto max-w-xl">
            {stage === 'review' && (
              <>
                {(undecided.length > 0 || needsListening) && (
                  <p className="mb-2 text-sm text-amber-200">
                    {undecided.length > 0 ? `Still to decide: ${undecided.length}.` : ''} {needsListening ? 'Tick the box after listening.' : ''}
                  </p>
                )}
                <button
                  type="button"
                  disabled={busy || undecided.length > 0 || needsListening}
                  onClick={() => void act(async () => { setDraft(await confirmDraft(draft.id, decisions, warningsChecked)); setStage('confirmed'); })}
                  className="min-h-[56px] w-full rounded-xl bg-emerald-400 text-lg font-bold text-slate-950 disabled:bg-slate-700 disabled:text-slate-400"
                >
                  Confirm handover
                </button>
              </>
            )}
            {stage === 'confirmed' && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void act(async () => { const c = await sendDraft(draft.id); setDraft({ ...draft, case_id: c.id }); setStage('sent'); })}
                className="flex min-h-[56px] w-full items-center justify-center gap-2 rounded-xl bg-sky-400 text-lg font-bold text-slate-950 disabled:bg-slate-700"
              >
                <Send className="h-5 w-5" aria-hidden /> Send to hospital
              </button>
            )}
            {stage === 'sent' && (
              <button type="button" onClick={() => { setDraft(null); setRecording(null); setReason(''); setStage('start'); }} className="min-h-[56px] w-full rounded-xl border border-slate-600 text-lg font-bold">New handover</button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
