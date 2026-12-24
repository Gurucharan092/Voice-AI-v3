> **Replaced by version 2** ("Feasibility report v2 - independent voice agent.md"). This version misread the goal and is kept only as a record.

# Can GoldenHour have its own lightweight local voice agent?

Feasibility report, 17 December 2026. Research only: no agent code has been written and the live app is unchanged.

Each number is marked **[measured]** (run on your Mac or in this project), **[published]** (someone else's figure) or **[estimate]**.

## The answer

| Question | Answer |
|---|---|
| Can a program understand free speech with no trained speech model at all? | **No.** |
| Can it use the speech recognition already in macOS, with no Whisper? | **Yes for English.** |
| Does that work offline for Hindi on your Mac? | **Apple does not list it.** Hindi Dictation exists, but not as on-device. |
| Does that work for Tamil? | **No.** Tamil is not on Apple's Dictation list at all. |
| Is there one local model that could hear and extract together? | **Possibly**, but it is a download of about 7 GB and Tamil is unproven. |

**So the full goal, all of English, Hindi and Tamil, offline, with no downloaded model, is not possible on this Mac with
anything I found.** An English agent is possible and worth testing.

**Recommendation:** approve a small English proof of concept, after a five-minute check of what your Mac really offers.
Keep the present fallback for Hindi and Tamil. Add a fallback with no AI at all as the last safety net (section 6).

## 1. Your motive, as I understand it

Groq Whisper stays the main path. When it fails, you want a light local agent of your own, not another round of
downloading and tuning Faster-Whisper models. It must handle the way paramedics in India really speak: English, Hindi,
Tamil and mixtures. It must never guess, and it must reuse the extraction, checks and ATMIST report you already have.

## 2. What exists today

| Part | Where | State |
|---|---|---|
| Groq Whisper, then Gemini | `backend/app/asr.py` | Works in earlier tests. Groq's model is `whisper-large-v3-turbo` |
| Cloud extraction | `backend/app/extract.py` | Groq, Gemini, Ollama, then rules |
| Local fallback | `backend/app/services/`, `local_ai_api.py` | Faster-Whisper, Llama 3.2 3B, Piper. Works; takes over when the cloud fails |
| Safety checks | `backend/app/utils/fact_check.py`, `number_words.py`, `second_listen.py` | Compare every value with what was heard |
| Report and confirmation | `report_service.py`, `handover_service.py` | ATMIST. Nothing is sent before the paramedic confirms |
| Phone's own speech | `frontend/src/lib/edge/` | Uses the browser's speech feature, with a rules parser |
| Screens | React: EMT, ER, Local handover | Work |
| Automated tests | `backend/tests/` | 628 passed at the last full run **[measured]** |

Gaps I found:

- **Groq has never been tested on your own recordings.** Its results in `test-audio/` come from computer-made voices:
  about 0.5 s per clip and every checked field right on the clean clips **[measured]**. That cannot be compared with
  the Faster-Whisper results on your real voice, so "Groq is more accurate" is likely but not yet shown.
- Only one reference transcript is verified by you (GH_TEST_001). No expected JSON is verified yet.
- **Groq's most common failure so far is its free limit, not the internet.** 28 of 33 clips in the cabin-noise run and 19 of 33
  in the loud-siren run ended in errors, and the saved messages say "rate limit" (Groq) or quota (Gemini) **[measured]**.
  So those noise results are incomplete, and a paid plan or fewer calls would prevent many fallbacks.

## 3. What was preserved

`research/faster_whisper_benchmarking/backup_2026-12-17/`: 363 files, 117.8 MB. All checksums match, no original
changed, and the copied database passes its integrity check. The folder's README lists what is not inside: above all the
Whisper and Llama model files, which are stored outside the project.

## 4. Is it technically possible?

Sound has to be turned into words by something that has **learned** how words sound. Ordinary LLMs read text, not sound.
`llama3.2:3b`, which you have, cannot hear audio. That learned knowledge can come from only four places.

### A. No model at all

Classic pattern matching compares a sound with stored examples. It suits short, separate commands from a small list,
usually from one speaker. A free handover has an open vocabulary, joined-up speech and different voices. **Not possible.**

Training your own from zero is the same problem in another form. Whisper learned from 680,000 hours of speech
**[published]**. You have about 10 minutes.

### B. What macOS already has (best match to your idea)

macOS 26 and later offer speech recognition to apps through Apple's Speech framework. It is still an AI model, but Apple
owns, stores and updates it. The first use of a language may make macOS fetch its language pack once.

| Language | On-device, according to Apple's list and developer reports |
|---|---|
| English (India) | Yes |
| Hindi | Dictation yes, **on-device not listed**. Without it, audio goes to Apple's servers, which is cloud |
| Tamil | Not listed for Dictation at all |

Other limits:

- The recogniser is told one language at the start. I found no support for mixed Hindi-English or Tamil-English.
- Apple's better dictation in macOS 27 needs an M3 or later. Yours is an M2.
- Apps cannot use Apple's newer speech-capable AI model. Its text model is available from M1 up, and could later replace
  Llama for extraction without a download.

### C. What Chrome already has

Chrome can recognise speech on the device after downloading a language pack. Its published plan includes Hindi, not Tamil.
It runs only inside the browser, not in Python, and GoldenHour already uses it in the phone fallback. Not a new direction.

### D. One model that hears and understands

Some newer models accept sound directly. Gemma 4 E2B runs in Ollama, which you already have, and could replace Whisper
**and** Llama with one model.

- Download about 7.2 GB, memory roughly 4 to 6 GB **[published]**. Possible on 16 GB, with little room beside other programs.
- Google tested Hindi speech. I found no Tamil result from Google. An independent study found E2B wrote Tamil in the
  correct script only 70% of the time, against 99% for Whisper Small **[published]**.
- A guide gives a limit of 30 seconds per audio clip. Your recordings are 33 to 83 seconds, so they would be cut in pieces.
- It can invent values, as Llama does. Hearing and extracting in one step also leaves no separate transcript to check
  against, so it must be asked for a transcript first.

**This is a download, so it needs your approval.** It is not a dedicated speech model, but it is not "no model" either.

### E. Cloud

Apple's servers, Chrome's default mode, Groq and Gemini. None counts as a local fallback.

## 5. Proposed design

```
Recording (original kept)
   |
Groq Whisper ---- works ----> transcript ----+
   | fails                                   |
Language check                               |
   |-- English --> macOS speech, on-device --+--> existing extraction --> existing checks
   |-- Hindi / Tamil --> present fallback ---+        --> paramedic confirms --> ATMIST
   |
Nothing works --> keep the audio, say so clearly, tap-in form (section 6)
```

| Component | Job | New? |
|---|---|---|
| Small Swift command-line helper | Gives a sound file to macOS speech, on-device only, and prints JSON | New, small |
| Python wrapper | Calls the helper and returns the same `Transcription` format as today | New, small |
| Extraction, number reading, fact check, confirmation, ATMIST | Unchanged | Reused |
| Audio test runner | Compares output with your verified transcripts | New; existing error-rate functions can be reused |

Why a Swift helper: Apple's speech feature is made for Swift, and a separate program keeps it out of your live app.
**The helper must refuse to run** when on-device is unavailable, so audio can never go to Apple by accident.

One problem to solve: today Whisper Small detects the language. Without it, the paramedic must choose the language, or the
agent has to try English and judge whether the result makes sense. Choosing is safer.

## 6. A fallback with no AI at all

Your goal is that it works in every language and for any new speech. One method truly does:

1. Save the recording.
2. Show large buttons and a number pad for age, BP, pulse, SpO2 and the main problem.
3. The paramedic taps them in, confirms and sends, **with the voice recording attached** for the doctor to play.

It needs no model, no internet for the form itself, and no language support. It cannot mishear. It is slower than speaking,
so it belongs at the end of the chain. I recommend it whatever you decide about the voice agent.

## 7. Languages: what is realistic

| Speech | macOS speech | One model (Gemma 4 E2B) | Present fallback |
|---|---|---|---|
| English | Realistic | Realistic | Good on your recordings **[measured]** |
| Hindi | Only if your Mac surprises us | Possible, untested | Works with confirmation **[measured]** |
| Hindi-English | Not expected | Unknown | Works with confirmation **[measured]** |
| Tamil | No | Doubtful | Works with confirmation, slow **[measured]** |
| Tamil-English | No | Doubtful | Works with confirmation, slow **[measured]** |

Mixed speech is hard for everyone: one 2026 study reports that 32.4% of words were wrong for Whisper on Tamil-English
without extra training **[published]**.

## 8. Time and memory

| Path | Time | Memory |
|---|---|---|
| Groq speech | About 0.5 s for short computer-made clips **[measured]** | None on the Mac |
| Present fallback, English | 11 to 17 s in total, latest runs **[measured]** | Up to 2.7 GB for the server, plus Ollama **[measured]** |
| Present fallback, Hindi | 55 to 62 s in total **[measured]** | Up to 2.3 GB, plus Ollama **[measured]** |
| Present fallback, Tamil | 57 to 102 s in total **[measured]** | Up to 2.3 GB, plus Ollama **[measured]** |
| macOS speech, English | A few seconds of speech recognition **[estimate]**. Published: 8 minutes of audio in 6.3 s on a faster M4 Pro | Not known. To be measured |
| Gemma 4 E2B | Not known for your Mac | 4 to 6 GB **[published]** |

The totals above include about 5 to 9 s for extraction with Llama **[measured]**. A new speech part would not change that.

## 9. Risks

| Risk | What we do |
|---|---|
| macOS speech tidies text and may drop "sorry, 118" | Test corrections early. If they disappear, the approach fails |
| It may "correct" a medical word or number | Keep the audio, compare with the verified transcript, confirm every value at first |
| Audio sent to Apple without notice | On-device only, refuse otherwise, and test with Wi-Fi off |
| Apple changes it in an update | Record the macOS version with every result |
| Works only on Apple devices | Accept for the laptop. An Android phone would need another solution |
| The gain is small: English already works in 11 to 17 s | Stop if the test does not show a clear gain |

## 10. The experiment I recommend

**Step 0. Ask your Mac (5 minutes, no recording).** A few read-only lines list which languages it can recognise on-device.
This settles Hindi and Tamil with evidence instead of web pages.

**Step 1. One English recording.** You record one new English handover with Voice Memos, not the browser. It is used only in
this track. You check the transcript and the expected values before they count as correct.

**Step 2. Run it with Wi-Fi off.** Record words wrong, numbers right, medical words right, time, memory and failures.

**Step 3. Four harder English recordings:** a correction, two different BP values, noise, fast speech.

| Continue only if | Limit |
|---|---|
| Wrong numbers shown as certain | 0 |
| Spoken corrections kept | All |
| Numbers right | At least as many as the present fallback on the same recordings |
| Speech recognition time | Under 5 s for a 60 s recording |
| Works with Wi-Fi off | Yes |

Hindi and Tamil are tested only if Step 0 shows them on-device. If not, the choice is: keep the present fallback for them
(my recommendation), or approve one trial of Gemma 4 E2B.

Groq should be run on the same recordings too, so that the comparison is fair. That needs your API key and sends those
recordings to Groq.

## 11. Two separate tracks

| | Track 1: Faster-Whisper | Track 2: voice agent |
|---|---|---|
| Question | Which downloaded speech model works best? | Can we do without one? |
| Folder | `research/faster_whisper_benchmarking/` | `research/independent_voice_agent/` |
| Recordings | GH_TEST_001 to 011 | New ones only |
| State | Preserved, read-only by agreement | Waiting for your approval |

The live app still contains the present fallback. Nothing was removed from it.

## 12. What I need from you

1. Approve Step 0 and the English proof of concept, or not.
2. Decide whether Gemma 4 E2B may be downloaded for one trial. My advice: not yet, wait for Step 0.
3. Decide whether to add the no-AI tap-in form.

## Sources

Checked on 17 December 2026.

- Apple, macOS feature list (Dictation and On-Device Dictation languages): https://www.apple.com/macos/feature-availability/
- TranscribeX, Apple's speech model, its languages and speed: https://www.transcribex.io/models/apple-on-device/
- Developer check on macOS 27.0.1, languages listed by the Mac: https://github.com/nervouna/alfred/issues/562
- Myna, word lists and language choice in Apple's speech tools: https://github.com/dhruvsaxena1998/myna/issues/373
- voice2text, what apps may and may not use in macOS 27: https://github.com/lucharo/voice2text/issues/250
- SuprFlow, M3 requirement and Hindi: https://suprflow.app/guides/dictate-in-every-language-on-mac
- Apple, text model on the command line in macOS 27: https://developer.apple.com/videos/play/wwdc2026/334/
- Chrome on-device speech, language list: https://github.com/WebAudio/web-speech-api/blob/main/explainers/on-device-speech-recognition.md
- Gemma 4 model card: https://ai.google.dev/gemma/docs/core/model_card_4
- Gemma 4 technical report: https://arxiv.org/pdf/2607.02770
- Gemma 4 sizes in Ollama: https://dev.to/jubinsoni/run-gemma-4-on-your-laptop-a-hands-on-guide-to-googles-latest-open-multimodal-llm-56a9
- Gemma 4 memory needs: https://unsloth.ai/docs/models/gemma-4 and https://tecadmin.net/models/gemma/
- Gemma 4 audio limit: https://aicybr.com/blog/gemma-4-ultimate-guide
- Script accuracy by language: https://arxiv.org/pdf/2604.08786
- Whisper training data: https://openai.com/index/whisper/
- Pattern-matching speech recognition and its limits: https://ceur-ws.org/Vol-3396/paper11.pdf
- Tamil-English mixed speech: https://link.springer.com/article/10.1186/s13636-026-00477-y

Not confirmed: the exact language list on **your** Mac, and whether Apple's tool for Hindi works on-device there. Some
developer pages suggest it might; none showed a result. Step 0 answers this. Some pages were read as summaries, not in full.
