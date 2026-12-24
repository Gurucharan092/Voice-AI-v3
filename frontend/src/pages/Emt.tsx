import { useCallback, useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Mic,
  MicOff,
  RefreshCw,
  Send,
  Upload,
  Wifi,
  WifiOff,
} from 'lucide-react';
import {
  backendReachable,
  confirmVitalsTap,
  fetchCase,
  fetchHealth,
  type HealthStatus,
  patchVitals,
  PIPELINE_TIMEOUT_MS,
  applyPipelineTimeoutFor,
  RequestTimeoutError,
  serverIsOnThisComputer,
  submitTextHandover,
  uploadEnrouteUpdate,
  uploadFollowupAnswer,
  uploadHandover,
  uploadReadbackReply,
} from '../lib/api';
import { currentSpeechGen, detectRecorderFormat, speakPrompt, speakText, stopSpeaking, unlockAudio } from '../lib/audio';
import { buildSmsHref, encodeSmsPacket, erSmsNumberConfigured } from '../lib/sms';
import { passRecording } from '../lib/localHandover';
import { isWav, maybeWav } from '../lib/wav';
import { buildDeviceCase, DEVICE_PARSER, devicePacket, isAffirmative, rescoreDeviceCase } from '../lib/edge';
import { deliver, flushOutbox, outboxItems, queueHandover } from '../lib/edge/outbox';
import {
  bestAlternative,
  FATAL_SPEECH_ERRORS,
  installOnDeviceSpeech,
  keepOnDevice,
  needsSpeechOnly,
  NO_AUDIO_MARKER,
  onDeviceSpeechState,
  speechErrorMessage,
  type OnDeviceSpeechState,
} from '../lib/edge/deviceSpeech';
import { useCaseSocket } from '../hooks/useCaseSocket';
import type { AvpuCode, CasePayload, FollowUpPrompt, Readback } from '../types/handover';
import SignOutButton from '../auth/SignOutButton';
import SecurityLayerOverlay from '../components/security/SecurityLayerOverlay';
import VoiceThread from '../components/VoiceThread';

type RecordIntent = 'initial' | 'answer' | 'update' | 'confirm';
type ConnStatus = 'idle' | 'recording' | 'processing' | 'retrying' | 'offline';

interface SpeechRecLike {
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  lang: string;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  onerror: ((ev: { error?: string }) => void) | null;
  start: () => void;
  stop: () => void;
}

// Manual toggle: recording runs until the paramedic taps STOP. The cap only stops a mic that was
// left on by mistake (and keeps uploads well under the 25 MB speech-to-text limit).
const SAFETY_MAX_RECORD_SEC = 300;

function formatElapsed(totalSec: number): string {
  const m = Math.floor(totalSec / 60);
  const s = totalSec % 60;
  return `${m}:${s.toString().padStart(2, '0')}`;
}

/** False when the phone sent only its own transcript and recorded no sound (Android). */
const mediaRecorded = (blob: Blob) => blob.size > NO_AUDIO_MARKER.length;

type SpeechLang = 'en-IN' | 'ta-IN' | 'hi-IN';

export default function EmtPage() {
  const navigate = useNavigate();
  const sentCaseId = (useLocation().state as { caseId?: string } | null)?.caseId;
  const [activeCase, setActiveCase] = useState<CasePayload | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  // Remembered: the paramedic picks the language they speak once, not on every shift
  const [speechLang, setSpeechLang] = useState<SpeechLang>(() => {
    try {
      const saved = window.localStorage.getItem('goldenhour.speechLang');
      return saved === 'ta-IN' || saved === 'hi-IN' || saved === 'en-IN' ? saved : 'en-IN';
    } catch {
      return 'en-IN';
    }
  });
  const [status, setStatus] = useState<ConnStatus>('idle');
  const [statusNote, setStatusNote] = useState<string>('Tap to speak your patient handover');
  const [isOnline, setIsOnline] = useState<boolean>(navigator.onLine);
  const [audioLevel, setAudioLevel] = useState<number>(0);
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [liveTranscript, setLiveTranscript] = useState<string>('');
  const [manualText, setManualText] = useState<string>('');
  const [pendingFollowup, setPendingFollowup] = useState<FollowUpPrompt | null>(null);
  const [smsPacket, setSmsPacket] = useState<string | null>(null);
  const [bayReadyBanner, setBayReadyBanner] = useState<string | null>(null);
  const [editingChip, setEditingChip] = useState<string | null>(null);
  const [chipDraft, setChipDraft] = useState<string>('');
  // On-device fallback: phone speech + rules parser when the AI keys or the connection fail
  const [deviceAsrForced, setDeviceAsrForced] = useState<boolean>(false);
  const [deliveryNote, setDeliveryNote] = useState<string | null>(null);
  const [outboxCount, setOutboxCount] = useState<number>(() => outboxItems().length);
  const [onDeviceSpeech, setOnDeviceSpeech] = useState<OnDeviceSpeechState>('unsupported');

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const speechRecRef = useRef<SpeechRecLike | null>(null);
  const liveTranscriptRef = useRef<string>('');
  // Phone speech recognition state for one recording
  const recordingActiveRef = useRef<boolean>(false);
  const stoppingRef = useRef<boolean>(false);
  const speechOnlyRef = useRef<boolean>(false);
  const speechErrorRef = useRef<string | null>(null);
  const speechEndedRef = useRef<boolean>(true);
  const speechEndRef = useRef<(() => void) | null>(null);
  const stopRecordingRef = useRef<() => void>(() => undefined);
  const wavUploadRef = useRef<boolean>(false);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const intentRef = useRef<RecordIntent>('initial');
  const timerRef = useRef<number | null>(null);
  const levelRafRef = useRef<number | null>(null);
  const activeCaseRef = useRef<CasePayload | null>(null);
  const pendingFollowupRef = useRef<FollowUpPrompt | null>(null);
  activeCaseRef.current = activeCase;
  pendingFollowupRef.current = pendingFollowup;

  useEffect(() => {
    void fetchHealth()
      .then((h) => {
        applyPipelineTimeoutFor(h);
        setHealth(h);
      })
      .catch(() => null);
    const onOnline = () => setIsOnline(true);
    const onOffline = () => {
      setIsOnline(false);
      setStatus('offline');
    };
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, []);

  const refreshHealth = useCallback(() => {
    void fetchHealth()
      .then((h) => {
        applyPipelineTimeoutFor(h);
        setHealth(h);
      })
      .catch(() => null);
  }, []);

  // Key health changes during a shift (quota runs out, a key is revoked): re-check every minute
  useEffect(() => {
    const id = window.setInterval(refreshHealth, 60000);
    return () => window.clearInterval(id);
  }, [refreshHealth]);

  /** Send everything made on the phone while offline, then show the server's copy of the case. */
  const syncOutbox = useCallback(async () => {
    if (!outboxItems().length) return;
    const synced = await flushOutbox();
    if (!synced.length) return;
    const current = activeCaseRef.current;
    const mine = synced.find((c) => c.id === current?.id);
    if (mine) {
      setActiveCase(mine);
      setSmsPacket(null);
      setStatus('idle');
    }
    setDeliveryNote(`Back online: full handover synced to the ER (${synced.map((c) => c.id).join(', ')}).`);
  }, []);

  useEffect(() => {
    const onOutbox = () => setOutboxCount(outboxItems().length);
    const onOnline = () => void syncOutbox();
    window.addEventListener('goldenhour-outbox', onOutbox);
    window.addEventListener('online', onOnline);
    const id = window.setInterval(() => {
      if (navigator.onLine && outboxItems().length) void syncOutbox();
    }, 15000);
    void syncOutbox();
    return () => {
      window.removeEventListener('goldenhour-outbox', onOutbox);
      window.removeEventListener('online', onOnline);
      window.clearInterval(id);
    };
  }, [syncOutbox]);

  useEffect(() => {
    void onDeviceSpeechState(speechLang).then(setOnDeviceSpeech);
    try {
      window.localStorage.setItem('goldenhour.speechLang', speechLang);
    } catch {
      // private mode: the choice just isn't remembered
    }
  }, [speechLang]);

  const refreshCaseState = useCallback(async () => {
    const current = activeCaseRef.current;
    if (!current) return;
    try {
      const latest = await fetchCase(current.id);
      setActiveCase(latest);
      if (latest.status === 'bay_ready' && latest.bay_number) {
        setBayReadyBanner(latest.bay_number);
      }
    } catch {
      // Ignore transient refresh failure
    }
  }, []);

  // Back from the local review screen: carry on with the case that was just sent (chat, bay ready)
  useEffect(() => {
    if (!sentCaseId) return;
    fetchCase(sentCaseId)
      .then((c) => {
        setActiveCase(c);
        setPendingFollowup(null);
        setStatusNote(`Sent to the hospital as ${c.id}`);
      })
      .catch(() => setStatusNote(`${sentCaseId} was sent, but could not be opened here. The hospital has it.`));
  }, [sentCaseId]);

  const wsConnected = useCaseSocket<{ case_id?: string; bay_number?: string; case?: CasePayload }>(
    activeCase && activeCase.llm_provider !== DEVICE_PARSER ? `/ws/emt/${activeCase.id}` : null,
    (msg) => {
      if (msg.event === 'bay.ready' && msg.data.bay_number) {
        setBayReadyBanner(msg.data.bay_number);
        if (msg.data.case) setActiveCase(msg.data.case);
        void speakPrompt('bay_ready', 'en', `ER Bay ${msg.data.bay_number} confirmed ready`);
      }
    },
    refreshCaseState,
  );

  const stopTracks = useCallback(() => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (levelRafRef.current) {
      window.cancelAnimationFrame(levelRafRef.current);
      levelRafRef.current = null;
    }
    try {
      speechRecRef.current?.stop();
    } catch {
      // Ignore speech recognition stop errors
    }
    speechRecRef.current = null;
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setAudioLevel(0);
  }, []);

  const triggerOfflineSms = useCallback((caseObj: CasePayload | null, reason: string) => {
    setStatus('offline');
    setStatusNote(reason);
    const fallbackAtmist = caseObj?.atmist ?? {
      age: null,
      sex: null,
      time_of_onset_min: null,
      mechanism_or_complaint: 'emergency handover',
      injuries_findings: [],
      vitals: {
        sbp: null,
        dbp: null,
        hr: null,
        rr: null,
        spo2: null,
        on_oxygen: null,
        temp_c: null,
        avpu: null,
        gcs: null,
        glucose_mgdl: null,
      },
      treatments: [],
      allergies: null,
      eta_min: null,
      language_detected: 'en',
    };
    const esi = caseObj?.scoring.esi.level ?? 2;
    setSmsPacket(encodeSmsPacket(fallbackAtmist, esi, caseObj?.id));
  }, []);

  /** Read the numbers back, then ask "correct?" in the paramedic's language */
  const speakReadback = useCallback(async (rb: Readback) => {
    stopSpeaking(); // a replay starts clean
    const gen = currentSpeechGen();
    await speakText(rb.text);
    if (gen !== currentSpeechGen()) return; // the paramedic answered mid-sentence: don't ask "correct?"
    await speakPrompt(rb.question_id, rb.language, rb.prompt_text, rb.prompt_text_en);
  }, []);

  const speakFollowup = useCallback(async (f: FollowUpPrompt) => {
    stopSpeaking();
    await speakPrompt(f.question_id, f.language, f.prompt_text, f.prompt_text_en);
  }, []);

  /** Put a phone-made case on the outbox and push it up the transport ladder (data -> tiny data -> SMS). */
  const sendDeviceCase = useCallback(async (c: CasePayload, newWords?: string) => {
    const packet = devicePacket(c);
    setSmsPacket(packet);
    const item = queueHandover({
      caseId: c.id,
      packet,
      atmist: c.atmist,
      newWords,
      vitalsConfirmed: Boolean(c.vitals_confirmed),
    });
    setDeliveryNote('Sending to the ER...');
    const { via, serverCase } = await deliver(item);
    if (via === 'data' && serverCase) {
      if (activeCaseRef.current?.id === serverCase.id) setActiveCase(serverCase);
      setSmsPacket(null);
      setStatus('idle');
      setDeliveryNote('Sent over data: the ER has the full handover.');
    } else if (via === 'tiny-data') {
      setDeliveryNote('Weak data: the 2G packet reached the ER. Full details sync when data is back.');
    } else {
      setDeliveryNote(
        c.vitals_confirmed
          ? 'No data: send the SMS below. Full details sync automatically when data is back.'
          : 'No data: check the read-back, then send the SMS below. Full details sync when data is back.',
      );
    }
  }, []);

  /** The read-back was confirmed on the phone. */
  const confirmOnDevice = useCallback(
    (c: CasePayload) => {
      const confirmed: CasePayload = { ...c, vitals_confirmed: true, vitals_confirmed_by: 'tap', readback: null };
      setActiveCase(confirmed);
      setStatusNote('Vitals confirmed on the phone');
      void sendDeviceCase(confirmed);
    },
    [sendDeviceCase],
  );

  /**
   * On-device fallback for one recording or typed handover: the phone's own transcript, read by the
   * rules parser on the phone, scored, read back, then sent by the best channel left.
   */
  const runOnDevice = useCallback(
    async (intent: RecordIntent, transcript: string, reason: string) => {
      const current = activeCaseRef.current;
      const text = transcript.trim();
      setStatus('offline');
      if (!text) {
        triggerOfflineSms(current, `${reason}. The phone heard no words: type the handover below to build the packet.`);
        return;
      }
      if (intent === 'confirm' && current && isAffirmative(text)) {
        confirmOnDevice(current);
        return;
      }
      const base = current && intent !== 'initial' ? current : null;
      const c = buildDeviceCase(text, { base, source: 'on-device speech' });
      setActiveCase(c);
      setPendingFollowup(null);
      setStatusNote(`${reason}: read on the phone. Check the numbers below.`);
      if (c.readback) void speakReadback(c.readback);
      await sendDeviceCase(c, text);
    },
    [triggerOfflineSms, confirmOnDevice, speakReadback, sendDeviceCase],
  );

  /** Cloud AI failed: the server's own pipeline reads the same recording and the paramedic reviews it. */
  const reviewLocally = useCallback(
    (recording: Blob, ext: string, reason: string) => {
      stopSpeaking();
      passRecording({ audio: recording, name: `handover.${ext}`, reason });
      navigate('/handover');
    },
    [navigate],
  );

  const submitAudioBlob = useCallback(
    async (recording: Blob, recordingExt: string, intent: RecordIntent, transcriptHint: string) => {
      let blob = recording;
      let extension = recordingExt;
      const current = activeCaseRef.current;
      const followup = pendingFollowupRef.current;

      if (!navigator.onLine) {
        // No internet, but a server on this same computer can still be reached
        const server = intent === 'initial' && mediaRecorded(recording) && serverIsOnThisComputer()
          ? await fetchHealth().catch(() => null)
          : null;
        if (server?.local_pipeline) {
          reviewLocally(recording, recordingExt, 'There is no internet');
          return;
        }
        await runOnDevice(intent, transcriptHint, 'No data connection');
        return;
      }

      setStatus('processing');
      setStatusNote(intent === 'initial' ? 'Transcribing & extracting ATMIST...' : 'Updating case...');
      setSmsPacket(null);

      // The server's own Whisper is transcribing and its computer cannot decode webm / mp4
      // (Windows Smart App Control blocks PyAV): send WAV, which needs no decoder
      ({ blob, extension } = await maybeWav(blob, extension, wavUploadRef.current));

      const send = (audio: Blob, ext: string) => {
        const filename = `handover.${ext}`;
        if (intent === 'confirm' && current) {
          return uploadReadbackReply(current.id, audio, filename, PIPELINE_TIMEOUT_MS, transcriptHint);
        }
        if (intent === 'answer' && current) {
          return uploadFollowupAnswer(
            current.id,
            audio,
            filename,
            followup?.question_id,
            PIPELINE_TIMEOUT_MS,
            transcriptHint,
          );
        }
        if (intent === 'update' && current) {
          return uploadEnrouteUpdate(current.id, audio, filename, PIPELINE_TIMEOUT_MS, transcriptHint);
        }
        return uploadHandover(audio, filename, PIPELINE_TIMEOUT_MS, transcriptHint);
      };

      try {
        let resp;
        try {
          resp = await send(blob, extension);
        } catch (err) {
          if (!(err instanceof Error && err.message.startsWith('NEEDS_WAV')) || isWav(blob)) throw err;
          // Cloud failed on this recording and the server's Whisper needs WAV: same recording, once more
          setStatusNote("Cloud speech failed: re-sending as WAV for the server's own Whisper...");
          const wav = await maybeWav(blob, extension, true);
          resp = await send(wav.blob, wav.extension);
        }

        setActiveCase(resp.case);
        setPendingFollowup(resp.followup);
        setStatus('idle');
        setStatusNote(
          `Synced via ${resp.case.asr_provider || 'ASR'} (${resp.case.latency_ms ?? '-'} ms)`,
        );

        // Voice loop: read the numbers back first; the follow-up question comes after they are confirmed
        const rb = resp.case.readback;
        if (intent === 'confirm') {
          const gen = currentSpeechGen();
          if (resp.ack_text) await speakText(resp.ack_text);
          if (gen === currentSpeechGen() && resp.case.vitals_confirmed && resp.followup) void speakFollowup(resp.followup);
        } else if ((intent === 'initial' || intent === 'update') && rb) {
          void speakReadback(rb);
        } else if (resp.followup && intent === 'initial') {
          void speakFollowup(resp.followup);
        }
      } catch (err) {
        if (err instanceof RequestTimeoutError || err instanceof TypeError) {
          // A slow AI provider is not the same as no network: only fall back to SMS when the
          // backend itself cannot be reached.
          setStatus('retrying');
          setStatusNote('Checking connection...');
          if (await backendReachable()) {
            setStatus('idle');
            setStatusNote('Server is slow but reachable. The ER board may already show this case; record again if not.');
            if (current) void refreshCaseState();
          } else {
            await runOnDevice(intent, transcriptHint, 'Server unreachable');
          }
        } else if (err instanceof Error && err.message.startsWith('LOCAL_REVIEW_NEEDED')) {
          reviewLocally(recording, recordingExt, 'Cloud AI is not working');
        } else if (err instanceof Error && err.message.startsWith('DEVICE_TRANSCRIPT_NEEDED')) {
          // Every cloud speech provider failed (bad key, quota, no internet on the server) and this
          // recording had no phone transcript: switch the phone's own speech recognition on.
          setDeviceAsrForced(true);
          refreshHealth();
          setStatus('idle');
          setStatusNote(
            speechErrorRef.current
              ? speechErrorMessage(speechErrorRef.current, !navigator.onLine)
              : 'Cloud speech-to-text is not working (API key). The phone now recognises speech itself: tap and speak again, or type below.',
          );
        } else {
          setStatus('idle');
          setStatusNote(err instanceof Error ? err.message : 'Upload failed');
        }
      }
    },
    [runOnDevice, reviewLocally, refreshCaseState, refreshHealth, speakReadback, speakFollowup],
  );

  const keysWork = Boolean(health?.groq_configured || health?.gemini_configured) && health?.ai?.mode !== 'fallback';
  // The server's own Whisper counts once its model is loaded; until then the phone listens as well
  const localWhisper = health?.local_asr ? health.local_asr_status?.state ?? 'ready' : null;
  const serverTranscribes = keysWork || localWhisper === 'ready';
  // Cloud keys down and the server's Whisper cannot decode webm: record straight to WAV uploads
  wavUploadRef.current = Boolean(health?.local_asr_wav_only) && !keysWork;
  const useDeviceSpeech = !serverTranscribes || deviceAsrForced || !isOnline;
  // New handovers do not need the phone's speech recognition when the server's own pipeline takes over
  const localPipeline = Boolean(health?.local_pipeline) && (isOnline || serverIsOnThisComputer());
  const isDeviceCase = activeCase?.llm_provider === DEVICE_PARSER;

  const startRecording = useCallback(
    async (intent: RecordIntent) => {
      if (status === 'recording') return;
      stopSpeaking(); // tapping to answer cuts off the question being read out (and keeps it off the mic)
      await unlockAudio();

      // The phone's own speech recognition runs only when the server cannot transcribe: no key, a
      // key that is not working (revoked, out of quota), or no data. While cloud or local Whisper
      // works it stays off (in local-AI mode that also keeps audio on the machine).
      const phoneListens = useDeviceSpeech && !(intent === 'initial' && localPipeline);
      const SpeechCtor = !phoneListens
        ? undefined
        : (window as unknown as { SpeechRecognition?: new () => SpeechRecLike }).SpeechRecognition ||
          (window as unknown as { webkitSpeechRecognition?: new () => SpeechRecLike }).webkitSpeechRecognition;
      if (phoneListens && !SpeechCtor) {
        setStatusNote('This browser has no speech recognition (use Chrome or Edge), so type the handover below.');
      }
      // Android: recognition and recording cannot share the microphone, so only recognise
      const speechOnly = Boolean(SpeechCtor) && needsSpeechOnly();

      if (!speechOnly && !navigator.mediaDevices?.getUserMedia) {
        setStatusNote('Microphone API requires HTTPS. Use "Upload Clip" or text box below.');
        return;
      }

      intentRef.current = intent;
      chunksRef.current = [];
      liveTranscriptRef.current = '';
      setLiveTranscript('');
      speechErrorRef.current = null;
      speechOnlyRef.current = speechOnly;
      stoppingRef.current = false;
      recordingActiveRef.current = true;
      mediaRecorderRef.current = null;

      if (SpeechCtor) {
        try {
          const rec = new SpeechCtor();
          let local = onDeviceSpeech === 'available';
          // Language pack downloaded: recognise on the phone, so it works with no data at all
          if (local) keepOnDevice(rec);
          rec.continuous = true;
          rec.interimResults = true;
          rec.maxAlternatives = 3; // pick the guess that kept the numbers
          rec.lang = speechLang;
          let committed = '';
          rec.onresult = (ev) => {
            let full = committed;
            for (let i = 0; i < ev.results.length; i++) {
              full += (full ? ' ' : '') + bestAlternative(ev.results[i]);
            }
            const cleaned = full.replace(/\s+/g, ' ').trim();
            liveTranscriptRef.current = cleaned;
            setLiveTranscript(cleaned);
          };
          rec.onerror = (ev) => {
            const code = ev?.error ?? '';
            if (code === 'language-not-supported' && local) {
              // No offline pack for this language after all: carry on with the online recogniser
              local = false;
              (rec as unknown as { processLocally?: boolean }).processLocally = false;
              return;
            }
            if (FATAL_SPEECH_ERRORS.has(code)) {
              speechErrorRef.current = code;
              setStatusNote(speechErrorMessage(code, !navigator.onLine));
            }
            // 'no-speech' / 'aborted' are harmless: onend restarts the recogniser
          };
          rec.onend = () => {
            // Chrome ends recognition after a pause; keep listening until STOP, unless it cannot work
            if (recordingActiveRef.current && !stoppingRef.current && !speechErrorRef.current) {
              committed = liveTranscriptRef.current;
              try {
                rec.start();
                return;
              } catch {
                // fall through: treat as ended
              }
            }
            speechEndedRef.current = true;
            speechEndRef.current?.();
            speechEndRef.current = null;
            // Phone-speech-only mode with a dead recogniser: nothing left to listen with
            if (speechOnlyRef.current && speechErrorRef.current && recordingActiveRef.current) stopRecordingRef.current();
          };
          speechEndedRef.current = false;
          rec.start();
          speechRecRef.current = rec;
        } catch {
          speechRecRef.current = null;
          speechEndedRef.current = true;
        }
      }

      if (speechOnly) {
        setStatus('recording');
        setElapsedSec(0);
        setStatusNote('Listening (phone speech recognition)... speak, then tap STOP');
        timerRef.current = window.setInterval(() => {
          setElapsedSec((prev) => {
            if (prev + 1 >= SAFETY_MAX_RECORD_SEC) stopRecordingRef.current();
            return prev + 1;
          });
        }, 1000);
        return;
      }

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            noiseSuppression: true,
            echoCancellation: true,
            autoGainControl: true,
          },
        });
        streamRef.current = stream;

        const { mimeType, extension } = detectRecorderFormat();
        const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
        mediaRecorderRef.current = recorder;

        // Live audio level meter
        const audioCtx = new (window.AudioContext ||
          (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)();
        const source = audioCtx.createMediaStreamSource(stream);
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 256;
        source.connect(analyser);
        const dataArray = new Uint8Array(analyser.frequencyBinCount);
        const updateLevel = () => {
          analyser.getByteTimeDomainData(dataArray);
          let peak = 0;
          for (let i = 0; i < dataArray.length; i++) {
            const amp = Math.abs(dataArray[i] - 128) / 128;
            if (amp > peak) peak = amp;
          }
          setAudioLevel(Math.min(100, Math.round(peak * 180)));
          levelRafRef.current = window.requestAnimationFrame(updateLevel);
        };
        updateLevel();

        recorder.ondataavailable = (ev) => {
          if (ev.data.size > 0) chunksRef.current.push(ev.data);
        };

        recorder.onstop = () => {
          const hint = liveTranscriptRef.current;
          stopTracks();
          void audioCtx.close();
          const finalMime = recorder.mimeType || mimeType || 'audio/webm';
          const blob = new Blob(chunksRef.current, { type: finalMime });
          if (blob.size > 0) {
            void submitAudioBlob(blob, extension, intentRef.current, hint);
          } else {
            setStatus('idle');
          }
        };

        recorder.start(250);
        setStatus('recording');
        setElapsedSec(0);
        setStatusNote(
          intent === 'confirm'
            ? 'Say "correct", or the right number (e.g. "pulse 128")... tap STOP when done'
            : intent === 'answer'
            ? 'Listening for follow-up answer... tap STOP when done'
            : intent === 'update'
              ? 'Listening for en-route update... tap STOP when done'
              : 'Listening... speak naturally, then tap STOP',
        );

        timerRef.current = window.setInterval(() => {
          setElapsedSec((prev) => {
            const next = prev + 1;
            if (next >= SAFETY_MAX_RECORD_SEC && recorder.state === 'recording') stopRecordingRef.current();
            return next;
          });
        }, 1000);
      } catch {
        recordingActiveRef.current = false;
        stopTracks();
        setStatus('idle');
        setStatusNote('Microphone permission denied or unavailable.');
      }
    },
    [useDeviceSpeech, localPipeline, onDeviceSpeech, speechLang, status, stopTracks, submitAudioBlob],
  );

  /**
   * STOP: the recogniser is usually half a second behind the speaker, so let it finish the last
   * phrase (up to 1.5 s) before the recording and its transcript are sent.
   */
  const stopRecording = useCallback(async () => {
    if (!recordingActiveRef.current || stoppingRef.current) return;
    stoppingRef.current = true;
    const rec = speechRecRef.current;
    if (rec && !speechEndedRef.current) {
      await new Promise<void>((resolve) => {
        const timer = window.setTimeout(resolve, 1500);
        speechEndRef.current = () => {
          window.clearTimeout(timer);
          resolve();
        };
        try {
          rec.stop();
        } catch {
          resolve();
        }
      });
    }
    recordingActiveRef.current = false;
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state === 'recording') {
      recorder.stop(); // onstop sends the audio with the transcript
      return;
    }
    // Phone speech only (Android): send the words, no audio
    const words = liveTranscriptRef.current.trim();
    stopTracks();
    if (!words) {
      setStatus('idle');
      setStatusNote(speechErrorMessage(speechErrorRef.current ?? '', !navigator.onLine));
      return;
    }
    void submitAudioBlob(new Blob([NO_AUDIO_MARKER], { type: 'audio/webm' }), 'webm', intentRef.current, words);
  }, [stopTracks, submitAudioBlob]);
  stopRecordingRef.current = () => void stopRecording();

  const handlePrimaryTap = () => {
    if (status === 'recording') {
      void stopRecording();
    } else if (status !== 'processing') {
      void startRecording('initial');
    }
  };

  const handleFileUpload = (ev: React.ChangeEvent<HTMLInputElement>) => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const ext = file.name.split('.').pop() || 'webm';
    void submitAudioBlob(file, ext, activeCase ? 'update' : 'initial', '');
    ev.target.value = '';
  };

  const handleTextSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!manualText.trim()) return;
    stopSpeaking();
    if (!navigator.onLine) {
      const typed = manualText.trim();
      setManualText('');
      await runOnDevice('initial', typed, 'No data connection');
      return;
    }
    setStatus('processing');
    try {
      const res = await submitTextHandover({
        transcript: manualText.trim(),
        case_id: null,
        mode: 'initial',
      });
      setActiveCase(res.case);
      setPendingFollowup(res.followup);
      setManualText('');
      if (res.case.readback) void speakReadback(res.case.readback);
      setStatus('idle');
      setStatusNote(`Parsed text handover (${res.case.id})`);
    } catch (err) {
      if (!(await backendReachable())) {
        const typed = manualText.trim();
        setManualText('');
        await runOnDevice('initial', typed, 'Server unreachable');
        return;
      }
      setStatus('idle');
      setStatusNote(err instanceof Error ? err.message : 'Failed to parse handover');
    }
  };

  const handleConfirmTap = async () => {
    if (!activeCase) return;
    stopSpeaking();
    if (isDeviceCase || !navigator.onLine) {
      confirmOnDevice(activeCase);
      return;
    }
    try {
      const res = await confirmVitalsTap(activeCase.id);
      setActiveCase(res.case);
      setPendingFollowup(res.followup);
      setStatusNote('Vitals confirmed');
      if (res.followup) void speakFollowup(res.followup);
    } catch {
      if (await backendReachable()) setStatusNote('Could not confirm: server error, try again');
      else confirmOnDevice(activeCase); // kept on the phone and sent with the 2G packet
    }
  };

  const saveChipEdit = async (field: string) => {
    if (!activeCase) return;
    const parsedNum = Number(chipDraft);
    const vitalsPatch: Record<string, unknown> = {};
    let etaPatch: number | undefined;

    if (field === 'avpu') {
      const code = chipDraft.trim().toUpperCase().slice(0, 1) as AvpuCode;
      if (['A', 'C', 'V', 'P', 'U'].includes(code)) vitalsPatch.avpu = code;
    } else if (field === 'eta_min') {
      if (!Number.isNaN(parsedNum)) etaPatch = parsedNum;
    } else if (!Number.isNaN(parsedNum)) {
      vitalsPatch[field] = parsedNum;
    }

    setEditingChip(null);
    /** Keep the correction on the phone: re-score, rebuild the packet, send by the best channel left */
    const applyOnDevice = () => {
      const edited = structuredClone(activeCase);
      Object.assign(edited.atmist.vitals, vitalsPatch);
      if (etaPatch !== undefined) edited.atmist.eta_min = etaPatch;
      const updated = rescoreDeviceCase(edited);
      setActiveCase(updated);
      void sendDeviceCase(updated);
    };
    if (isDeviceCase || !navigator.onLine) {
      applyOnDevice();
      return;
    }

    try {
      const res = await patchVitals(activeCase.id, { vitals: vitalsPatch, eta_min: etaPatch });
      setActiveCase(res.case);
    } catch {
      if (await backendReachable()) {
        setStatusNote('Correction not saved: server error. Try again.');
      } else {
        // Offline: keep the correction on the phone and put it in the SMS packet
        setStatus('offline');
        setStatusNote('Server unreachable: correction kept on the phone and added to the 2G packet');
        applyOnDevice();
      }
    }
  };

  const v = activeCase?.atmist.vitals;
  const usingLocalAi = Boolean(health && !health.groq_configured && !health.gemini_configured && health.local_asr);
  const usingLocalBrowserMode = health && !health.groq_configured && !health.gemini_configured && !health.local_asr;
  const offlineNow = !isOnline || status === 'offline';
  const keysBroken = Boolean(health) && !usingLocalBrowserMode && !usingLocalAi && (health?.ai?.mode === 'fallback' || deviceAsrForced);
  const showFallback = offlineNow || keysBroken;
  // With a case open, follow-ups and updates still use the phone's speech, so the older panel is right then
  const localFallback = !activeCase && localPipeline && (showFallback || Boolean(usingLocalBrowserMode));
  const KEY_STATE_TEXT: Record<string, string> = {
    invalid_key: 'key rejected',
    quota: 'out of quota',
    unreachable: 'unreachable',
    missing: 'no key',
    provider_error: 'provider error',
    error: 'failing',
  };
  const keyProblems = (['groq', 'gemini'] as const)
    .map((p) => {
      const st = health?.ai?.[p]?.state;
      return st && KEY_STATE_TEXT[st] ? `${p === 'groq' ? 'Groq' : 'Gemini'}: ${KEY_STATE_TEXT[st]}` : null;
    })
    .filter(Boolean)
    .join(' · ');
  const languagePicker = (
    <div className="flex gap-1.5">
      {(
        [
          { code: 'en-IN', label: 'English (IN)' },
          { code: 'ta-IN', label: 'தமிழ் (Tamil)' },
          { code: 'hi-IN', label: 'हिन्दी (Hindi)' },
        ] as const
      ).map((lang) => (
        <button
          key={lang.code}
          type="button"
          onClick={() => setSpeechLang(lang.code)}
          className={`flex-1 py-1.5 px-2 rounded-lg font-bold transition ${
            speechLang === lang.code ? 'bg-sky-400 text-slate-950' : 'bg-slate-900 text-slate-300 border border-slate-700'
          }`}
        >
          {lang.label}
        </button>
      ))}
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col justify-between p-4 max-w-md mx-auto select-none">
      <SecurityLayerOverlay portal="emt" caseId={activeCase?.id ?? null} />
      {/* Full-screen Bay Ready Banner */}
      {bayReadyBanner && (
        <div className="fixed inset-0 z-50 bg-emerald-600 text-slate-950 flex flex-col items-center justify-center p-6 text-center animate-pulse">
          <CheckCircle2 className="w-24 h-24 mb-4" />
          <p className="text-xl font-bold uppercase tracking-widest">ER Confirmation</p>
          <h1 className="text-5xl font-black mt-2">BAY {bayReadyBanner} READY</h1>
          <p className="text-lg font-medium mt-3">Proceed directly to Bay {bayReadyBanner}</p>
          <button
            type="button"
            onClick={() => setBayReadyBanner(null)}
            className="mt-8 px-8 py-4 rounded-2xl bg-slate-950 text-emerald-300 text-lg font-bold"
          >
            Acknowledge
          </button>
        </div>
      )}

      {/* Top Status Bar */}
      <header className="flex items-center justify-between gap-2 pb-3 border-b border-slate-800">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-amber-400">GoldenHour EMT</h1>
          <p className="text-xs text-slate-400">
            {activeCase ? `Case ${activeCase.id}` : 'Ready for voice handover'}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {activeCase && isDeviceCase && (
            <span className="px-2 py-1 rounded-full text-xs font-semibold bg-orange-500/20 text-orange-300">
              On phone
            </span>
          )}
          {activeCase && !isDeviceCase && (
            <span
              className={`px-2 py-1 rounded-full text-xs font-semibold ${
                wsConnected ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-800 text-slate-400'
              }`}
            >
              {wsConnected ? 'WS Live' : 'WS Reconnecting'}
            </span>
          )}
          <span
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold ${
              isOnline && status !== 'offline'
                ? 'bg-sky-500/20 text-sky-300'
                : 'bg-rose-500/20 text-rose-300'
            }`}
          >
            {isOnline && status !== 'offline' ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
            {isOnline && status !== 'offline' ? 'Online' : 'Offline 2G'}
          </span>
          <SignOutButton />
        </div>
      </header>
      <a href="/handover" className="mt-3 block rounded-xl border border-amber-400/50 px-3 py-2.5 text-center text-sm font-semibold text-amber-300">
        Local handover: record, review, confirm, send
      </a>

      {localFallback && (
        <div role="status" className="mt-3 rounded-xl bg-orange-500/10 border border-orange-500/50 px-3 py-2 text-sm text-orange-100">
          <strong>{offlineNow ? 'No internet.' : 'Cloud AI is not working.'}</strong>{' '}
          {!offlineNow && keyProblems ? `${keyProblems}. ` : ''}
          Record as usual: local AI reads it, and you check it before it is sent.
        </div>
      )}

      {usingLocalAi && (
        <div className="mt-3 rounded-xl bg-violet-500/10 border border-violet-500/40 px-3 py-2 text-xs text-violet-200">
          <strong>Local AI Active:</strong> on-device Whisper speech-to-text
          {health?.local_llm ? ` + ${health.local_llm_model ?? 'local LLM'} extraction` : ' + rule-based extraction'}.
          No API keys, and speech is transcribed on this machine. Each handover takes ~15–30 s on a laptop CPU; you can also type below.
        </div>
      )}

      {showFallback && !localFallback && (
        <div className="mt-3 rounded-xl bg-orange-500/10 border border-orange-500/50 px-3 py-2 text-xs text-orange-100 space-y-2">
          <div>
            <strong>On-device fallback active</strong>{' '}
            {offlineNow
              ? '(no data connection).'
              : `(cloud AI not working${keyProblems ? `: ${keyProblems}` : ''}).`}{' '}
            {!offlineNow && localWhisper === 'ready'
              ? "The server's own Whisper transcribes your recording"
              : !offlineNow && localWhisper === 'loading'
                ? "The server's Whisper is still loading, so the phone listens meanwhile"
                : 'The phone recognises speech'}
            , a rules parser reads the numbers, and triage is scored. Confirm every number in the read-back.
          </div>
          <div className="flex flex-wrap gap-1 text-[10px] font-semibold">
            {[
              !offlineNow && localWhisper === 'ready' ? 'Speech: server Whisper' : 'Speech: phone',
              'Reading: rules parser',
              'Triage: NEWS2 / ESI',
              'Send: data → 2G packet → SMS',
            ].map((step) => (
              <span key={step} className="px-1.5 py-0.5 rounded bg-orange-500/15 border border-orange-500/30">
                {step}
              </span>
            ))}
          </div>
          {languagePicker}
          {onDeviceSpeech === 'downloadable' && !offlineNow && (
            <button
              type="button"
              onClick={() =>
                void installOnDeviceSpeech(speechLang).then((ok) => {
                  void onDeviceSpeechState(speechLang).then(setOnDeviceSpeech);
                  setStatusNote(ok ? 'Offline speech pack ready: speech now works with no data' : 'Speech pack download failed');
                })
              }
              className="w-full py-1.5 rounded-lg bg-orange-500/20 border border-orange-500/40 font-bold"
            >
              Download offline speech pack ({speechLang}) for no-signal areas
            </button>
          )}
          {onDeviceSpeech === 'available' && (
            <p className="text-[11px] text-orange-200/80">Offline speech pack installed: speech works with no data.</p>
          )}
        </div>
      )}

      {health && !usingLocalBrowserMode && !usingLocalAi && !showFallback && (
        <div className="mt-3 rounded-xl bg-emerald-500/10 border border-emerald-500/40 px-3 py-2 text-xs text-emerald-200">
          <strong>Cloud AI Active:</strong>{' '}
          {health.groq_configured
            ? 'Groq Whisper (auto Tamil/Hindi/English) + LLM extraction enabled.'
            : 'Gemini Flash multimodal audio + extraction enabled.'}
        </div>
      )}

      {usingLocalBrowserMode && !offlineNow && !localFallback && (
        <div className="mt-3 rounded-xl bg-sky-500/10 border border-sky-500/40 px-3 py-2 text-xs text-sky-200 space-y-2">
          <div>
            <strong>API key not set</strong> (<code>GROQ_API_KEY</code> / <code>GEMINI_API_KEY</code>): your browser
            recognises speech and a keyword parser reads the handover. Pick your spoken language below. For AI
            extraction with automatic Tamil/Hindi/English, add a key in <code>.env</code> (see{' '}
            <code>.env.example</code>).
          </div>
          {languagePicker}
        </div>
      )}

      {/* Main Voice Capture Area */}
      <main className="flex-1 flex flex-col justify-center gap-3.5 my-3">
        <button
          type="button"
          onClick={handlePrimaryTap}
          disabled={status === 'processing'}
          className={`w-full rounded-3xl p-6 flex flex-col items-center justify-center gap-2.5 transition-all shadow-2xl border-2 ${
            status === 'recording'
              ? 'bg-rose-600/25 border-rose-500 scale-[0.99]'
              : status === 'processing'
                ? 'bg-amber-500/15 border-amber-500/50 opacity-80'
                : 'bg-slate-900 border-slate-700 active:scale-[0.98] hover:border-amber-400'
          }`}
        >
          <div
            className={`w-20 h-20 rounded-full flex items-center justify-center ${
              status === 'recording'
                ? 'bg-rose-500 text-white animate-pulse'
                : 'bg-amber-500 text-slate-950'
            }`}
          >
            {status === 'recording' ? <MicOff className="w-9 h-9" /> : <Mic className="w-9 h-9" />}
          </div>
          <span className="text-2xl font-extrabold tracking-tight">
            {status === 'recording'
              ? `STOP (${formatElapsed(elapsedSec)})`
              : status === 'processing'
                ? 'PROCESSING...'
                : activeCase
                  ? 'NEW HANDOVER'
                  : 'TAP TO SPEAK'}
          </span>
          <span className="text-xs text-slate-300 text-center max-w-xs">{statusNote}</span>

          {/* Live Transcript Preview while speaking */}
          {status === 'recording' && (
            <p className="text-xs text-emerald-300 bg-slate-950/80 px-3 py-1.5 rounded-lg w-full text-center min-h-[28px]">
              {useDeviceSpeech
                ? liveTranscript || 'Listening for speech (on the phone)...'
                : 'Recording audio for Whisper (auto Tamil / Hindi / English)...'}
            </p>
          )}

          {/* Audio Level Meter */}
          <div className="w-full max-w-xs h-2 bg-slate-800 rounded-full overflow-hidden">
            <div
              className="h-full bg-emerald-400 transition-all duration-75"
              style={{ width: `${audioLevel}%` }}
            />
          </div>
        </button>

        {/* Vitals read-back: the numbers heard, waiting for "correct" or a correction */}
        {activeCase?.readback && (
          <section className="rounded-2xl bg-emerald-500/10 border-2 border-emerald-400/60 p-3.5 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-emerald-300">Read-back: is this correct?</span>
              <button
                type="button"
                onClick={() => activeCase.readback && void speakReadback(activeCase.readback)}
                className="text-xs text-emerald-200 underline"
              >
                Repeat
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {activeCase.readback.items.map((item) => (
                <span
                  key={item.field}
                  className="px-2.5 py-1 rounded-lg bg-slate-950/70 border border-emerald-500/30 text-sm font-bold text-white"
                >
                  <span className="text-emerald-300 font-semibold mr-1">{item.label}</span>
                  {item.value}
                </span>
              ))}
            </div>
            <p className="text-xs text-slate-300">{activeCase.readback.prompt_text}</p>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={status === 'processing'}
                onClick={() => void handleConfirmTap()}
                className="flex-1 py-2.5 rounded-xl bg-emerald-500 text-slate-950 text-sm font-extrabold disabled:opacity-40"
              >
                ✓ Correct
              </button>
              <button
                type="button"
                disabled={status === 'processing'}
                onClick={() => (status === 'recording' ? void stopRecording() : void startRecording('confirm'))}
                className="flex-1 py-2.5 rounded-xl bg-slate-800 border border-emerald-500/40 text-emerald-200 text-sm font-bold disabled:opacity-40"
              >
                {status === 'recording' && intentRef.current === 'confirm' ? 'Stop' : 'Say it / correct it'}
              </button>
            </div>
          </section>
        )}

        {/* Follow-up prompt card (non-intrusive, 1 tap to answer or skip); waits until the read-back is answered */}
        {pendingFollowup && activeCase && !activeCase.readback && (
          <section className="rounded-2xl bg-sky-500/15 border border-sky-400/50 p-3.5 space-y-2.5">
            <div className="text-xs font-bold uppercase tracking-wider text-sky-300">
              Suggested Follow-Up ({pendingFollowup.field})
            </div>
            <p className="text-sm font-semibold text-white">{pendingFollowup.prompt_text}</p>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={status === 'processing'}
                onClick={() =>
                  status === 'recording' ? void stopRecording() : void startRecording('answer')
                }
                className="flex-1 py-2 rounded-xl bg-sky-500 text-slate-950 text-sm font-bold"
              >
                {status === 'recording' && intentRef.current === 'answer'
                  ? 'Stop Answer'
                  : 'Speak Answer'}
              </button>
              <button
                type="button"
                onClick={() => {
                  stopSpeaking();
                  setPendingFollowup(null);
                }}
                className="px-4 py-2 rounded-xl bg-slate-800 text-slate-300 text-sm font-semibold"
              >
                Skip
              </button>
            </div>
          </section>
        )}

        {/* Secondary Actions: En-route Update + Pre-recorded Clip Upload */}
        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            disabled={!activeCase || status === 'processing'}
            onClick={() => (status === 'recording' ? void stopRecording() : void startRecording('update'))}
            className="flex items-center justify-center gap-2 py-3 px-4 rounded-2xl bg-sky-500/20 border border-sky-500/40 text-sky-200 font-semibold text-sm disabled:opacity-40"
          >
            <RefreshCw className="w-4 h-4" />
            En-Route Update
          </button>

          <label className="flex items-center justify-center gap-2 py-3 px-4 rounded-2xl bg-slate-900 border border-slate-700 text-slate-200 font-semibold text-sm cursor-pointer">
            <Upload className="w-4 h-4" />
            Upload Clip
            <input type="file" accept="audio/*" className="hidden" onChange={handleFileUpload} />
          </label>
        </div>

        {/* Parsed Output Preview & 1-Tap Vitals Verification Chips */}
        {activeCase && v && (
          <section className="rounded-2xl bg-slate-900/90 border border-slate-800 p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                Heard &amp; Extracted
              </span>
              <span className="text-xs font-bold px-2 py-0.5 rounded bg-rose-500/20 text-rose-300">
                {activeCase.scoring.esi.label} · N2 {activeCase.scoring.news2.total_score}
              </span>
            </div>

            {activeCase.transcript && (
              <p className="text-xs text-slate-300 bg-slate-950/70 rounded-lg px-2.5 py-1.5 border border-slate-800">
                “{activeCase.transcript}”
              </p>
            )}

            <p className="text-sm font-bold text-white capitalize">
              {activeCase.atmist.age ?? '?'}
              {activeCase.atmist.sex ?? ''} · {activeCase.atmist.mechanism_or_complaint || 'Handover'}
            </p>

            <div className="flex flex-wrap gap-1.5">
              {[
                { key: 'sbp', label: `SBP ${v.sbp ?? '--'}`, val: v.sbp ?? '' },
                { key: 'dbp', label: `DBP ${v.dbp ?? '--'}`, val: v.dbp ?? '' },
                { key: 'hr', label: `HR ${v.hr ?? '--'}`, val: v.hr ?? '' },
                { key: 'spo2', label: `SpO2 ${v.spo2 ?? '--'}%`, val: v.spo2 ?? '' },
                { key: 'rr', label: `RR ${v.rr ?? '--'}`, val: v.rr ?? '' },
                { key: 'glucose_mgdl', label: `Sugar ${v.glucose_mgdl ?? '--'}`, val: v.glucose_mgdl ?? '' },
                { key: 'avpu', label: `AVPU ${v.avpu ?? '--'}`, val: v.avpu ?? 'A' },
                { key: 'eta_min', label: `ETA ${activeCase.atmist.eta_min ?? '--'}m`, val: activeCase.atmist.eta_min ?? '' },
              ].map((chip) => (
                <button
                  key={chip.key}
                  type="button"
                  onClick={() => {
                    setEditingChip(chip.key);
                    setChipDraft(String(chip.val));
                  }}
                  className="px-2.5 py-1 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-semibold"
                >
                  {chip.label}
                </button>
              ))}
            </div>

            {editingChip && (
              <div className="flex items-center gap-2 pt-1">
                <input
                  value={chipDraft}
                  onChange={(e) => setChipDraft(e.target.value)}
                  placeholder={editingChip === 'avpu' ? 'A / C / V / P / U' : 'Enter value'}
                  className="flex-1 px-3 py-2 rounded-xl bg-slate-950 border border-amber-500/60 text-sm"
                />
                <button
                  type="button"
                  onClick={() => void saveChipEdit(editingChip)}
                  className="px-4 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-bold"
                >
                  Save
                </button>
              </div>
            )}
          </section>
        )}

        {/* Two-way voice conversation with the ER doctor + AI copilot prompts */}
        {activeCase && isDeviceCase && (
          <p className="text-[11px] text-slate-400 text-center">
            Chat with the ER opens once this case reaches the server{outboxCount ? ' (waiting for data)' : ''}.
          </p>
        )}
        {activeCase && !isDeviceCase && (
          <VoiceThread
            caseId={activeCase.id}
            portal="emt"
            browserSpeech={useDeviceSpeech}
            wavUpload={wavUploadRef.current}
            defaultSpeechLang={speechLang}
            onCaseUpdated={setActiveCase}
          />
        )}

        {/* Quick Text Handover Input */}
        <form onSubmit={(e) => void handleTextSubmit(e)} className="flex gap-2">
          <input
            value={manualText}
            onChange={(e) => setManualText(e.target.value)}
            placeholder="Or type handover (e.g. 60 F stroke BP 180/100 HR 88)..."
            className="flex-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 placeholder:text-slate-500"
          />
          <button
            type="submit"
            disabled={!manualText.trim() || status === 'processing'}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold disabled:opacity-40"
          >
            Send
          </button>
        </form>

        {deliveryNote && (
          <p className="text-[11px] text-center text-orange-200 bg-orange-500/10 border border-orange-500/30 rounded-lg px-2 py-1.5">
            {deliveryNote}
            {outboxCount > 0 ? ` · ${outboxCount} waiting to sync` : ''}
          </p>
        )}

        {/* 2G SMS Fallback Card */}
        {(smsPacket || !isOnline) && (
          <section className="rounded-2xl bg-amber-500/10 border border-amber-500/50 p-3.5 space-y-2">
            <div className="flex items-center justify-between text-amber-300 text-xs font-bold uppercase">
              <span className="inline-flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4" /> 2G SMS Fallback (&lt;160 chars)
              </span>
              <span>{(smsPacket ?? '').length}/160</span>
            </div>
            <code className="block text-xs break-all bg-slate-950 p-2 rounded-lg text-amber-200 border border-slate-800">
              {smsPacket ||
                encodeSmsPacket(
                  activeCase?.atmist ?? {
                    age: null,
                    sex: null,
                    time_of_onset_min: null,
                    mechanism_or_complaint: 'handover',
                    injuries_findings: [],
                    vitals: {
                      sbp: null,
                      dbp: null,
                      hr: null,
                      rr: null,
                      spo2: null,
                      on_oxygen: null,
                      temp_c: null,
                      avpu: null,
                      gcs: null,
                      glucose_mgdl: null,
                    },
                    treatments: [],
                    allergies: null,
                    eta_min: null,
                    language_detected: 'en',
                  },
                  activeCase?.scoring.esi.level ?? 2,
                  activeCase?.id,
                )}
            </code>
            <a
              href={buildSmsHref(
                smsPacket ||
                  encodeSmsPacket(
                    activeCase?.atmist ?? {
                      age: null,
                      sex: null,
                      time_of_onset_min: null,
                      mechanism_or_complaint: 'handover',
                      injuries_findings: [],
                      vitals: {
                        sbp: null,
                        dbp: null,
                        hr: null,
                        rr: null,
                        spo2: null,
                        on_oxygen: null,
                        temp_c: null,
                        avpu: null,
                        gcs: null,
                        glucose_mgdl: null,
                      },
                      treatments: [],
                      allergies: null,
                      eta_min: null,
                      language_detected: 'en',
                    },
                    activeCase?.scoring.esi.level ?? 2,
                  activeCase?.id,
                  ),
              )}
              className="w-full inline-flex items-center justify-center gap-2 py-3 rounded-xl bg-amber-500 text-slate-950 font-bold text-sm"
            >
              <Send className="w-4 h-4" /> Open SMS App (1-Tap Send)
            </a>
            {!erSmsNumberConfigured && (
              <p className="text-[11px] text-amber-300/80 text-center">
                No ER number set (VITE_ER_SMS_NUMBER): pick the recipient in the SMS app.
              </p>
            )}
          </section>
        )}
      </main>

      {/* Footer Quick SMS Trigger */}
      <footer className="pt-2 border-t border-slate-900 flex items-center justify-between text-xs text-slate-500">
        <span>HTTPS mic capture ready</span>
        <button
          type="button"
          onClick={() => triggerOfflineSms(activeCase, 'Manual 2G SMS packet preview')}
          className="text-amber-400 underline"
        >
          Generate 2G SMS Packet
        </button>
      </footer>
    </div>
  );
}
