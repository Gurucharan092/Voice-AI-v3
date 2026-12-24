# Local AI: what is built, what was measured, how to run it

Status on 16 December 2026: **Stage 1 done. Stage 2 pipeline and review screen built.**
The main EMT screen uses the cloud first. If the cloud fails, a new recording moves to the local review screen, `/handover`.

## Start the app

```bash
bash ~/Desktop/Voice-AI-v2/start_local.sh
```

Click Open EMT. Started this way, the app always uses the local screen. Open a second tab as ER to see what reaches the hospital.

## When the cloud fails

```bash
bash ~/Desktop/Voice-AI-v2/start_local.sh --cloud-first   # keys from backend/.env, local AI if they fail
bash ~/Desktop/Voice-AI-v2/start_local.sh --broken-keys   # test: wrong keys on purpose
```

If Groq and Gemini both fail on speech or on extraction (wrong or missing key, quota, timeout, no internet), the
server creates no case and answers `LOCAL_REVIEW_NEEDED`. The EMT screen gives the same recording to
`/api/handover/process` and opens the review. After sending, "Main EMT screen" carries on with the case. If the
local pipeline fails too, the recording is kept on the screen with "Try this recording again".

- Switched off with `LOCAL_PIPELINE_FALLBACK=false`. Used only if Faster-Whisper and the Whisper model are already on
  the server, so a hosted copy without them keeps the older phone-speech fallback.
- With no internet it works only when the server runs on the same computer as the browser.
- New recordings only. Typed handovers, follow-up answers and en-route updates still use the older fallback
  (phone speech and the rules parser), which sends without this review.

Tested on 16 December 2026 in a Linux browser with wrong keys, real Whisper Small and GH_TEST_001, and a stand-in for
Llama: wrong keys, no internet, and a failing local pipeline. The same day Guru ran it on the M2 MacBook Pro with the
real models and GH_TEST_001 (English): wrong keys, then Wi-Fi off. Both opened the review, with only the blood pressure
to confirm. Not yet tried with Hindi or Tamil, or with working keys that fail part-way.

## Set up and check

```bash
bash ~/Desktop/Voice-AI-v2/backend/scripts/setup_local_ai.sh
```

Install Ollama first from https://ollama.com/download and open it once. The script sets up Python,
downloads the models, runs every check and saves the output in
`backend/tests/audio_tests/results/setup_log.txt`. It can be run again at any time.

Single checks, from `backend/` after `source .venv/bin/activate`:

| Command | What it does |
|---|---|
| `python scripts/check_asr.py` | Transcribes every file in `tests/audio_tests/recordings` |
| `python scripts/check_asr.py --only GH_TEST_002 --language hi` | One recording, language chosen |
| `python scripts/check_llm.py` | 12 transcripts through the real local model, scored |
| `python scripts/check_llm.py --replay` | Re-checks the saved Llama answers; needs no model |
| `python scripts/check_pipeline.py` | Recordings through the whole pipeline, prints each report |
| `python scripts/check_tts.py` | Speaks one confirmation message |
| `python -m pytest -q` | All automated tests (no models needed) |
| `uvicorn app.main:app --port 8000` | Starts the API |

## Parts

| Part | File | Runs on |
|---|---|---|
| Speech to text | `app/services/asr_service.py` | Faster-Whisper. English: Small, CPU, INT8. Hindi: large-v3-turbo. Tamil: livewhisper-ta-medium |
| Extraction | `app/services/llm_service.py` | Ollama, `llama3.2:3b` |
| Fact check | `app/utils/fact_check.py` | Plain Python rules |
| Spoken numbers | `app/utils/number_words.py` | English, Hindi, Tamil |
| Text to speech | `app/services/tts_service.py` | Piper, `en_US-ljspeech-medium` |
| Pipeline and confirmation | `app/services/handover_service.py` | Python, SQLite table `handover_drafts` |
| ATMIST report | `app/services/report_service.py` | Plain Python rules |
| API | `app/local_ai_api.py` | FastAPI |

Audio -> Whisper -> original transcript (kept as is) -> Llama -> fact check -> values with a status.

Each value is `extracted`, `missing`, `uncertain` or `conflicting`. `paramedic_confirmed` is reserved
for a person. A conflicting value is left empty and all candidates are listed. A corrected value keeps
the earlier one in `corrected_from`.

## API

All need an EMT sign-in (`Authorization: Bearer demo-emt` in demo mode) except health.

| Endpoint | Send | Get |
|---|---|---|
| `POST /api/asr/transcribe` | form: `audio`, optional `language` (en, hi, ta) | text, segments, doubtful words, warnings, times |
| `POST /api/llm/extract` | `{"transcript": "..."}` | values, status of each field, what needs review, times |
| `POST /api/tts/generate` | `{"text": "...", "language": "en"}` | WAV audio |
| `GET /api/health` | | which parts are ready |
| `POST /api/handover/process` | form: `audio`, optional `language` | draft: transcript, values, report, what needs review, times |
| `GET /api/drafts/{id}` and `/audio` | | the draft, and the original recording |
| `POST /api/drafts/{id}/confirm` | `{"decisions": {"vitals.pulse": 106}, "warnings_checked": true}` | confirmed report. `null` means unknown |
| `POST /api/drafts/{id}/send` | | puts a confirmed handover on the hospital board |

Order: process, review, confirm, send. `confirm` answers 409 while an uncertain or conflicting field has no
decision, or while a "speech may be missing" warning is not marked as checked. `send` answers 409 unless the
draft is confirmed, and works only once. If Ollama is down, a draft is still made from the transcript with the
numbers the rules can find, all marked for confirmation.

Errors: 413 too large, 422 unusable input, 502 unusable model answer, 503 model not available.

## Measured so far

Whisper Small, CPU, INT8, run in macOS on the project's M2 MacBook Pro (16 GB) on 16 December 2026.
One recording per language is too few to judge a model.

| Recording | Word error rate | Numbers right | Time |
|---|---|---|---|
| GH_TEST_001, English, 56 s | 5.0% | 10 of 10 | 7.7 s |
| GH_TEST_002, Hindi, 54 s | not scored: no verified transcript | | 14.0 s |
| GH_TEST_005, Tamil-English, 83 s | not scored: no verified transcript | | 80.4 s |

Loading the model took 43.9 s on the first run, including the download.
Piper: 1.3 s the first time and 0.15 s after that, for 6 s of speech.

Llama 3.2 3B through Ollama, 12 written test transcripts, median 4.5 s each:

| | Llama alone | After the fact check |
|---|---|---|
| Fields right | 108 of 138 | 138 of 138 |
| Invented values | 28 | 0 |

**Read this with care.** The rules were improved using these same 12 answers, so the second column shows that
known mistakes are handled, not how the system does on new speech. New recordings are needed for that.

Complete pipeline with Whisper Small and Llama 3.2 3B, same Mac:

| Recording | Total | Result |
|---|---|---|
| GH_TEST_001, English | 18.5 s | Every value right. Only the blood pressure needed confirming |
| GH_TEST_002, Hindi | 21.7 s | Partly usable. 8 fields needed confirming |
| GH_TEST_005, Tamil-English | 109.1 s | Not usable. Much of the speech was not transcribed |

Hindi and Tamil, models compared on the same Mac (`scripts/compare_asr.py`). Scored on the numbers only.
Tamil: the speaker checked the blood pressure (104/86) and SpO2 (94) by ear; both differ from the script he read,
which had made the Tamil model look worse (6 of 9). Hindi is still scored against the script, so it is a guide only:

| Model | Runs on | Numbers | Time |
|---|---|---|---|
| **large-v3-turbo, Hindi (chosen)** | GPU | 7 of 9 | 27.9 s for 54 s |
| large-v3-turbo, Hindi | CPU | 7 of 9 | 75.5 s |
| faster-whisper-hinglish-prime, Hindi | GPU | 7 of 9, but wrote part of the speech twice | 23.8 s |
| **livewhisper-ta-medium, Tamil (chosen)** | GPU | 8 of 9 | 58.3 s for 83 s |
| livewhisper-ta-medium, Tamil | CPU | 8 of 9 | 117.8 s |

The Tamil model is vasista22/whisper-tamil-medium (IIT Madras, Apache 2.0) in Faster-Whisper format. GPU support
in CTranslate2 is experimental; if it fails, the CPU takes over. Only one of these models is kept in memory.
The Tamil miss is the breathing rate: "பத்தொம்போது" (19) was written as an ordinary word. It sounds almost as close to 89,
so the app asks for the number instead of suggesting one.
One recording was heard as BP 104/56, 104/86 (right) and 104/96 by different models, so every number in Hindi and Tamil
must be confirmed by the paramedic.

Findings:

- **No hint is given to Whisper.** The app's older hint made it write "52-year-old male" on GH_TEST_002,
  which was never spoken. A plain word list made it skip the blood sugar.
- **Whisper Small is not reliable on Hindi and Tamil yet.** It can repeat one word and skip real speech.
  On GH_TEST_005 the start was garbled and the blood glucose sentence was dropped. The service reports
  repeated, garbled and dropped speech in `warnings`. Stage 3 should include `large-v3-turbo` as well as Tiny to Medium.
- **Given a garbled Tamil transcript, Llama invented a headache, a past operation and milk and spice allergies**, in Tamil.
  The first version of the fact check only read English words and showed them as facts. Now every Hindi or Tamil word must
  have been heard, an unreliable transcript makes every value "please confirm", and AI guesses are never one-tap options.
- **Llama must not be trusted alone.** It invented "diabetes" and "hypertension", turned "possible stroke" into
  "stroke", used the arrival time as the start time, and added a dose ("1000ml") that was not spoken.
- Whisper wrote "146 or 84" for "146 over 84". The fact check keeps the value and asks for confirmation.

## English on two new patients, 16 December 2026

Spoken freely from a list of facts, not read out. 33 s and 36 s of speech took 11.7 s and 11.4 s on the Mac.

| | What Whisper wrote | What went wrong then | Now |
|---|---|---|---|
| GH_TEST_007 | "Her pulse is 110. Oh sorry, it is 118" | **110 was shown as certain** | 118, "Corrected from 110" |
| GH_TEST_007 | "Breeding rate is 30", "in another 12 minutes" | asked without need | accepted |
| GH_TEST_008 | "his right arm is broken with a cut on his head" | **Llama left it out, nothing said so** | the spoken words are offered |
| GH_TEST_008 | "SPO 297" | 97 had to be typed | 97 is offered, must be confirmed |
| GH_TEST_008 | (nothing about diabetes) | Llama copied "not diabetic" from its instructions | ignored unless diabetes was mentioned |

Whisper got every number right except "SPO 297". The fixes were made with these recordings, so new ones are needed to
judge them. Injuries are now searched for in Hindi and Tamil too (see below).

## Second takes and the first free Tamil recording, on the Mac

| Recording | Numbers heard right | Total time | Result at that moment |
|---|---|---|---|
| GH_TEST_007, English, 43 s | all, with "110, oh sorry, 118" read as 118 | 11.9 s | every value right, but "asthma attack" became "breathlessness" |
| GH_TEST_008, English, 37 s | all | 11.5 s | every value right, 1 tap (arrival time) |
| GH_TEST_006, Tamil-English, 52 s | 8 of 8 | 45.6 s | **a man was shown as female, as certain**; age, BP and SpO2 were not filled in |

Compared with the list of facts the speaker was given. Fixed afterwards: the sex, English numbers in Tamil letters,
"BP 118 74" without "by", and spoken events such as "asthma attack". In Tamil every value must now be confirmed.

## A patient the rules had never seen, start to finish

GH_TEST_009, English, 54 s, made up by the speaker and recorded in the app on the Mac: suspected stroke, 68-year-old woman.
16.8 s to the review, 4 values confirmed by hand, sent as GH-B203A7. The values sent match the transcript. One thing was
lost: **GCS 13 had no field** (the review only showed a note). GCS is now read, shown and sent. "BP178", "SP02" and
"estimated time of arrival ... is 7 minutes" no longer need a tap. The recording contained no spoken correction.

The same patient again, 37 s, started with `--broken-keys`: 15.5 s to the review, 2 values confirmed (BP and SpO2), sent
as GH-7FC842 with GCS 13, and the hospital board answered with "bay 2 ready". The app scores "drowsy" as V (responds to
voice) for NEWS2.

## Hindi and Tamil: what is proven and what is not

Proven on recordings: the numbers of one Hindi recording and two Tamil ones. Only checked with written phrases so far
(`tests/test_fact_check_hindi_tamil.py`): injuries with body part, bleeding, vomiting, seizures, falls, accidents,
bandage and painkiller, corrections with "sorry", and "not". Until more recordings are right, **every Hindi and Tamil value must
be confirmed by hand**.

Found while checking: when "not conscious" was said and the model answered "alert", the app accepted "alert", in every
language including English. It is now always a question. The same holds for "no chest pain" returned as "chest pain".

## Two listens for Hindi and Tamil

| Recording | What the first listen got | What was lost |
|---|---|---|
| GH_TEST_010, Tamil, 63 s | age, "102, sorry, 108", SpO2, sugar, arrival | "he is diabetic", "no drug allergies", "by" in BP 160/95 |
| GH_TEST_011, Hindi, 82 s | nearly everything, spelled oddly: "एक सो साथ बाई पिचानवे" (160/95), "बनावे सारी सारी आतन्वे" (92, sorry, 98) | sex, BP and the corrected pulse were not read by the rules |

Whisper Small, asked to write the same Tamil recording in English, kept what the Tamil model lost, and made other mistakes
(age 25 for 52, "fell from his bed" for the stairs, SpO2 907). So Hindi and Tamil are now heard twice (`LOCAL_SECOND_LISTEN`):

- The language model reads the English version. The rules read both (`app/utils/second_listen.py`).
- Same value in both: shown with "Heard in both listens". Different: both are shown and the paramedic chooses.
- Heard in one only: offered and marked so. Guessed by the model and heard in neither: dropped.
- Nothing is certain. Agreement is not proof: both listens can make the same mistake.

Run on the Mac with the real Llama on 17 December 2026 (`scripts/check_pipeline.py`):

| Recording | Audio | Total time | Second listen | Values heard differently, shown as a choice |
|---|---|---|---|---|
| GH_TEST_002, Hindi | 54 s | 54.6 s | 14.5 s | age |
| GH_TEST_011, Hindi | 82 s | 62.3 s | 13.7 s | age |
| GH_TEST_005, Tamil | 83 s | 94.3 s | 23.6 s | sex, BP, SpO2 |
| GH_TEST_006, Tamil | 52 s | 57.1 s | 12.9 s | main problem |
| GH_TEST_010, Tamil | 63 s | 101.7 s | 10.1 s | none |

All 32 spoken numbers were filled in or were the first choice. **These five recordings were used to write the rules, so this
is not an accuracy figure.** New recordings are needed for that. Fixed after this run: a misheard number shown as a dose
("pain killer (907)"), half a blood pressure (40/80), and the same thing listed twice.

## Cloud services still used by the live app

Removed in Stage 2, once the replacements are proven:

- Groq, then Gemini, for speech (`app/asr.py`), extraction (`app/extract.py`) and the copilot (`app/copilot.py`).
- The browser's speech recognition, which in Chrome normally uses Google's servers.
- Supabase is used only for accounts, and only if it is configured.

The new services accept only an Ollama address on this computer and refuse Ollama's cloud models.

## Voices and licences

- Piper is GPL-3.0. Check this before distributing the app.
- English `en_US-ljspeech-medium`: public domain recordings. The common `lessac` voice has restrictive terms.
- Hindi: `hi_IN-pratham` and `hi_IN-priyamvada` are CC BY-NC-SA (non-commercial). `hi_IN-rohan` uses IIT Madras
  data under its own licence. None is switched on.
- Tamil: not found among the official voices checked. A separately published one exists and is untested.
