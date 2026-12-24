# Building GoldenHour's own voice agent for the fallback stage

Revised feasibility report, 17 December 2026. It replaces version 1, which misread the goal.
Research only: no agent code has been written, and the live app and the backup are unchanged.

Numbers are marked **[measured]** (on this project), **[published]** (someone else's study) or **[estimate]**.

## The answer

**Yes, you can build your own, if it has a clear job.** A small recogniser that you design and train yourself can
realistically learn the part that matters most: **numbers, vital signs and common medical words**. It cannot realistically
learn to write down any free sentence as well as Groq does.

| Part of a handover | Own small recogniser |
|---|---|
| "BP 160 by 95, pulse 102, sorry 108" | Realistic goal |
| "Diabetic, no allergies, broken arm, gave oxygen" | Realistic for words it was trained on |
| "He slipped while climbing the stairs at home" | Not realistic. Marked as unclear, with the audio kept |

**Recommendation:** build it in small steps, beginning with English numbers and vital signs, and stop if a step fails its test.

## 1. Your goal, corrected

You want to **develop your own voice agent**, with its own design, logic and parts, as the alternative to the downloaded
local speech models. Trained models and AI are allowed. What you do not want is to download another ready-made speech
model, to put everything into one big model, or to redesign GoldenHour.

Version 1 got this wrong. It treated "independent" as "no trained model" and spent its effort on macOS speech.

## 2. Where it fits

```
Paramedic records  ->  Groq Whisper  ->  existing extraction  ->  existing checks  ->  paramedic confirms  ->  ATMIST
                          |                    ^
                          | fails              | same transcript format
                          v                    |
                    YOUR VOICE AGENT  ---------+
```

Only the box in the fallback position is new. Two facts about today's app matter here:

- **Gemini is already tried when Groq fails.** Your agent would take over when the cloud as a whole fails. Whether it
  should come before or after Gemini is your decision.
- **Extraction also uses Groq, then Gemini.** When both are down, today's fallback uses Llama, another downloaded model.
  The rules written for this project may be able to replace it: with **no language model at all**, they filled or offered
  10 to 14 fields in each of nine test recordings **[measured]**. Those transcripts came from Whisper, and the rules were
  tuned on most of them, so this is encouraging, not proof.

## 3. What the research shows

**A model trained for one job can beat a general one.** A 2023 study tested spoken numbers in Tamil and Hindi **[published]**:

| Model | Tamil words wrong | Hindi words wrong |
|---|---|---|
| Trained by the authors for numbers only | **15.1%** | **7.6%** |
| Whisper Small, further trained on Tamil and Hindi | 93.4% | 85.7% |

This supports your idea. But read it fully:

- 26% of the Tamil and 15% of the Hindi number phrases still had a mistake. That is why every value must be confirmed.
- Training used 56,000 Tamil and 35,000 Hindi samples, far more than you can record alone.
- The Whisper model had been trained further on general speech, not on numbers. So the study shows the value of training for the
  task. It does not show that Whisper is bad at numbers: on your recordings today's fallback hears them well **[measured]**.

**Small models are enough for small vocabularies.** One model with under 10,000 parameters recognised short English commands
with 96.6% accuracy **[published]**. A 13-million-parameter recogniser for free English speech is a 46 MB file **[published]**,
but it learned from about 1,000 hours of speech.

**Computer-made voices alone are not enough.** In one study, training only on synthetic speech gave 56.7% accuracy, and the same
number of real examples gave 88.7% **[published]**. Real recordings are needed.

**Open Indian speech data exists.** IndicVoices has 3,200 transcribed hours in 22 languages, typically 122 hours per language,
with a licence that allows use with credit **[published]**. This is data, not a model.

**Your handovers are only partly predictable.** In 24 English handovers and test texts in this project, 83% of the words in a
text had appeared in another one on average, and 58% in the worst case **[measured]**. Numbers and labels repeat. The story does not.

## 4. Possible designs and what each depends on

| | Design | Downloaded speech model | Internet | Hindi, Tamil, mixed | Independent? |
|---|---|---|---|---|---|
| **A** | **Own small trained recogniser, with own decoder and agent logic** | No | No | Possible for numbers and known words | **Most** |
| B | Own agent logic around another speech service, such as Sarvam | No | **Yes** | Strongest | Logic only |
| C | Own agent logic around macOS speech | No (Apple manages it) | No | English only | Logic only |
| D | Own matching of sounds against your recorded words | No | No | Any language, but one speaker | Full, but weak |
| E | Further training of a ready-made model | **Yes** | No | Good | Least. Breaks your rule |

**A is the one that matches your goal.**

**B is worth knowing about.** Sarvam is an Indian provider that advertises mixed Tamil-English and Hindi-English speech, costs about
₹0.49 a minute, and states that audio stays in India. On an independent Hindi test it had 13.1% of words wrong, against 26.4%
for Whisper large-v3 **[published]**. It would cover "Groq is over its limit", but not "there is no internet", and audio leaves
the laptop. It must never be called a local fallback.

**C and D** are useful as a second opinion at most.

## 5. The proposed agent

| Step | What it does | Built by you? | Depends on |
|---|---|---|---|
| 1. Audio check | Converts sound, measures noise, finds speech and pauses | Yes, ordinary code | NumPy; the app's existing converter |
| 2. Recogniser | Turns sound into speech sounds | **Yes: your design, your training** | PyTorch; open speech data; your recordings |
| 3. Handover decoder | Looks for "label + number" and known words; everything else becomes "unclear" | Yes | Your word list in three languages |
| 4. Agent logic | Keeps corrections, compares two readings, lists what is missing, can ask for it | Yes | The app's existing follow-up questions |
| 5. Adapter | Returns the transcript format the app already uses | Yes, small | None |

**Why one recogniser can handle mixed speech.** It would learn one shared set of speech sounds for English, Hindi and Tamil,
and the decoder would hold words from all three. "Pulse நூத்தி ரெண்டு" is then simply a known label followed by a known number, with no
need to detect the language first. This is a sound design idea, **not yet tested**.

**What "unclear" looks like:**

    Woman 34 [unclear 0:05-0:14] BP 128 over 76, pulse 110 sorry 118, SpO2 89

The review page already shows warnings for speech that was not written down, so no redesign is needed.

## 6. How this differs from downloading another model

| | Downloaded model | Your agent |
|---|---|---|
| Who designed and trained it | Someone else | You |
| What it knows | General speech | Ambulance handovers |
| When it does not know | Often writes something plausible | Says "unclear" |
| Languages | One chosen per recording | Mixed in one sentence (goal) |
| Size | About 0.5 to 1.6 GB each **[estimate]** | Under 50 MB (goal) |
| Can you explain every part? | No | Yes |

**It is not free of dependencies:** it needs PyTorch, open speech data and real recordings. If we started from someone's
trained sound model to save time, part of the independence would be lost. I would ask you first.

## 7. Languages

| Speech | Numbers and vital signs | Known medical words | Free story |
|---|---|---|---|
| English | Good chance | Good chance | Unlikely |
| Hindi | Reasonable chance | Possible | Unlikely |
| Tamil | Possible, hardest | Possible | Unlikely |
| Mixed | Possible through the shared design | Possible | Unlikely |

These are judgements from the studies above, **not test results**. Nothing may be called supported before it passes on your recordings.

Hindi has its own difficulty: nearly every number from 0 to 99 is a separate word. Tamil and English build most numbers from a few parts.

## 8. Will it run on your Mac?

| | Your agent | Today's fallback |
|---|---|---|
| Model size | Under 50 MB (goal) | Several GB in all **[estimate]** |
| Memory | A few hundred MB **[estimate]** | Up to 2.7 GB for the server, plus Ollama **[measured]** |
| Time for a 60 s recording | 1 to 3 s **[estimate]** | 11 to 17 s English, 55 to 62 s Hindi, 57 to 102 s Tamil, whole pipeline **[measured]** |

**Running it is easy. Training is the hard part.** The small English numbers model can be trained on the Mac **[estimate]**. Larger
training needs a rented or free online GPU. That is used only while building, with open data and your practice recordings, never patients.

## 9. What can be reused

Everything except the recogniser: audio conversion, number reading in three languages (`number_words.py`), the fact check
(`fact_check.py`), transcript format, error-rate functions (`text_metrics.py`), follow-up questions and their voice prompts,
confirmation, ATMIST report, hospital board.

They are imported, not copied, and not changed. The Faster-Whisper folder is not used.

## 10. Risks and effort

| Risk | Why it matters | Answer |
|---|---|---|
| **A confident wrong number** | A recogniser with few words tries to fit every sound to one of them | "Unclear" as a real choice; two readings must agree; every value confirmed |
| Works for your voice only | Training on one person teaches one voice | Test on other people from step 3 |
| Too little data | The published number models used tens of thousands of samples | Open data; stop early if it does not work |
| Siren and engine noise | Most errors in the number study came from noise and poor audio | Add noise in training; refuse very noisy audio |
| The main problem is missed | It is often free speech | Marked unclear; the paramedic listens and types it |
| It may never beat today's fallback | That one hears free speech | Compare on the same recordings before any switch |

| Step | Effort for one person, part-time **[estimate]** |
|---|---|
| English numbers and vital signs, your voice | 1 to 2 weeks |
| Hindi and Tamil numbers, your voice | 2 to 4 weeks more |
| Several speakers and noise | 1 to 2 months more |
| Common medical words in three languages | 2 to 3 months more |

## 11. The experiment

**Step 1. One test recording.** You record one new English handover in Voice Memos. It is **never used for training**. You check its
transcript and the expected values.

**Step 2. Practice recordings.** You read a list of numbers and vital signs for about 20 to 30 minutes, in short parts. I prepare
the list and a script that cuts and labels the recordings. You never use the browser.

**Step 3. Train and test.** Train the small recogniser, then run it on the test recording and later on other people.

**Continue to Hindi and Tamil only if:**

| Test | Needed |
|---|---|
| Wrong number shown without a warning | 0 |
| Numbers right, new recordings, your voice | 95% or more |
| Spoken corrections kept | All |
| Unknown speech marked unclear, not turned into a value | Always |
| Time for a 60 s recording | Under 5 s |
| Wi-Fi off | Works |

If it fails after the planned data, we stop, write down why, and keep today's fallback. That is still a valid research result.

## 12. Decisions for you

1. Approve design A and the English experiment, or not.
2. May open speech data be downloaded for training? It is data, not a model, but the files can be large.
3. Should another online service (design B) be tested later for the case "Groq is over its limit but the internet works"?

## Sources

Read on 17 December 2026, some of them as summaries.

- Tamil and Hindi spoken numbers: https://aclanthology.org/2023.dravidianlangtech-1.15.pdf
- Very small command recogniser: https://arxiv.org/pdf/2106.04140
- 13-million-parameter English recogniser, 46 MB: https://catalog.ngc.nvidia.com/orgs/nvidia/teams/nemo/models/stt_en_conformer_ctc_small_ls
- Training with synthetic speech: https://arxiv.org/pdf/2002.01322
- IndicVoices data: https://github.com/AI4Bharat/IndicVoices and licence https://pr.iith.ac.in/newsletter/download/24/KID%2020250306.pdf
- Hindi benchmark including Sarvam and Whisper: https://arxiv.org/pdf/2606.21408
- Sarvam prices: https://docs.sarvam.ai/api/getting-started/pricing
- Sarvam, mixed Tamil-English: https://www.sarvam.ai/apis/speech-to-text/tamil
- Sarvam, where data is stored (its own statement): https://www.sarvam.ai/trust-center
- macOS on-device languages: https://www.apple.com/macos/feature-availability/

Measured in this project: the saved test results, the word-overlap count and the rules-only run, made on 17 December 2026 without
changing any file.
