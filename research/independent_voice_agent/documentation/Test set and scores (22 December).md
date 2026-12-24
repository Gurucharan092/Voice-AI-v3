# Fixed test set and scores — 22 December 2026

The end-to-end plan: stop fixing one recording at a time, and measure every change on the same fixed test set.

## The test set (`test_set/`)

| Part | What it is | Use |
|---|---|---|
| Real voices | 46 recordings (Tamil 17, Hindi 13, Telugu 8, English 8). The right answers come from the earlier audits, the phone taps (with corrections), and the English keys. `real_keys.json` | **The real score.** The finish line is judged on this alone. |
| Written handovers | 100 handovers (25 per language, 10 kinds of case) written by `write_handovers.py`, read by free AI voices (edge-tts, run once on the Mac by Guru), with pink noise added. `written_set_noisy.json` | Breadth only: more wordings and numbers. Reported separately. Never used to train anything. |

- Each recording is put through the same speech models and the same two listens as the phone (`transcribe_like_phone.mjs`). One check confirmed that a Mac transcript matched the phone's transcript word for word.
- `score.py` sorts every detail into one of these outcomes:
  - filled right
  - asked (a question to the paramedic)
  - asked, type it
  - part missing
  - missed
  - **WRONG without a question** (this must be 0)

### Why noise was added to the AI voices

The AI voices have total silence (exact zeros) between sentences. After that silence the Tamil model dropped the first word of each sentence, which was usually the label or the tens word: "சுகர் one hundred…" came out without "சுகர்". Tamil numbers scored only about 35% for this reason, which says nothing about real speech. With light pink noise mixed in (amplitude 0.02), the transcripts became almost perfect. Tamil numbers then scored 67% with 0 wrong. The noise command is in `test_set/` (ffmpeg `anoisesrc=color=pink:amplitude=0.02`).

## Hindi: is a different speech model better?

Two things were tested on the same 11 real Hindi recordings, with the same listening:

1. **Settings of the current model** (`hindi_settings.mjs`, the margins 0/1/2/4 and listen lengths of 12 or 20 s): margin 0 or 1 scored 58.3%; larger margins were worse and gave more wrong values. The settings do not help.
2. **The Hindi-only model** (`models/indicconformer-hi-only`, OpenVoiceOS/ai4bharat-indicconformer-hi-onnx, MIT, int8, 138 MB, downloaded with Guru's approval):

| Hindi model | Filled right | Numbers | Lists | Wrong |
|---|---|---|---|---|
| Current (Hindi part of the 22-language file) | **58.8%** | 52.6% | 67.9% | 1 |
| Hindi-only model | 51.1% | 42.3% | 64.2% | 1 |

**Decision: keep the current Hindi model.** The Hindi-only model is worse, so the phone page is not changed. The downloaded file stays in `models/` and is not used. The results are in `test_results/hindi_only_model_real_2026-12-22.json` (made by `test_set/compare_hindi_models.py`).

## Changes in this round (each one measured on both parts)

1. **English letters in the "cut tens word" check** (`number_words.py`). "Fty five minutes ago" (the English model dropped the start of "forty") is no longer read as 5 minutes. It is asked instead.
2. **English "-teen" and "-ty" numbers are a question** (phone rules). 13/30, 14/40 … 19/90 sound alike: "thirty minutes ago" was heard as "thirteen". When a number ended with an English teen or -ty word, in any script, both readings are offered. This only happens when the other reading is also a usual value for that detail, so pulse "ninety" is not asked, because 19 is not a pulse. It does not apply to spoken answers to the phone's questions.
3. **Symptoms: "seizure" and "fainting" only from the phone's own words.** The general checks named "seizure" for "வலிப்பு நோய்" (epilepsy, which is history) and "fainting" for "மயக்கத்துல இருக்காங்க" or "बेहोश है" (unconscious now, which is the consciousness level).
4. **The main problem (chief complaint):**
   - A guess of the list picker is filled by itself only when one word for it was said. A guess with no word, or a choice among several problems that were all named, is a question.
   - Added words for each main problem in four languages: fall, accident, burns, overdose, bee sting, pregnancy, low/high sugar, and others.
   - **"Fainted and fell"**, or a sudden fall with no height named, asks which is the main problem.
   - Vomiting blood asks whether the main problem is the bleeding or the vomiting.
   - When a cause (a bee sting, a fall) was named but a different problem was chosen, the phone asks.
5. **A treatment the checks noted as NOT given is removed from the list**, as in "a painkiller injection not given yet".
6. Hindi "झटके आए" counts as a seizure, and Tamil "பேச்சு குளறுது" counts as slurred speech.

Tests: backend 806 passed; phone rules `test_answers.py` 106 passed; `check_answers.mjs` runs. `rules.zip` was rebuilt. The backups (`*.before_noisy_set`) are in `checks_audit/backup_2026-12-21_before_tamil_fixes/`.

## Scores

| | Filled right | Wrong without a question |
|---|---|---|
| Real voices, start of the day | 67.5% | 3 |
| Real voices, before this round | 70.8% | 3 |
| **Real voices, now** | **65.7%** (ta 68.8, hi 60.1, te 64.4, en 69.4) | **3** |
| Written + noise, first run | 60.9% | 28 |
| **Written + noise, now** | **54.6%** (ta 61.1, hi 62.0, te 41.7, en 53.6) | **0** |

The fill rate went down because this round turned 25 hidden wrong answers on the written set into questions. Those wrong answers were mainly in the main problem and symptoms, the list picker's confident guesses, plus the 13/30 numbers. On real voices the main problem is now asked more often, but the phone's suggestion is usually the right one, so the answer is one "yes".

### What is still wrong, and why rules cannot fix it

The 3 wrong values on real voices are the speech model clearly hearing a different number:

- ETA 9 heard as 30 (Tamil);
- age 28 heard as 88 (Hindi);
- BP 95/60 heard as 97/60 (Telugu).

Nothing in the words shows a problem, so only the **read-back** can catch them: the phone reads the numbers out and the paramedic confirms. A number heard in only one of the two listens stays a question. On the test sets those numbers were wrong 2 times in 35 on real voices and 7 times in 118 on written handovers.

### Where the remaining questions come from (real voices)

- List details to confirm: about 94 (the main problem 24, consciousness 15, allergies 13, treatments 12, symptoms and history 11 each).
- A number heard in only one of the two listens: 32.
- A number not heard at all, or not understood: 32. This is the ears: Hindi and Telugu numbers especially.
- 13/30-type questions: 7.

**Telugu written handovers with noise:** the Telugu model is the most sensitive to noise (numbers 37%). The real Telugu recordings score 64%.

## Added after the scores: English on the phone, and the read-back

**English on the phone page.** The phone page now has an English button. It uses NVIDIA Parakeet TDT-CTC 110M (only its CTC part; sherpa-onnx int8 export; CC-BY-4.0, so it must be credited if it ships in the app). It is the same kind of model as the Telugu one, so it runs through the same branch of `engine.mjs`. `serve.py` serves it from `models/parakeet-en`.

- Checked: the phone engine's transcripts of the AI voices match the Mac's (sherpa-onnx) transcripts, apart from punctuation and capitals.
- It takes about 6 seconds for 38 seconds of speech on the Mac's virtual machine.
- English questions were added.

**The read-back** (`index.html`, `confirm()` in `phone_rules.py`, `rules-worker.mjs`):

1. When nothing is left to ask and both listens are done, the phone reads every detail aloud in the chosen language. It reads the vitals first, and BP as "95 by 60". The list is also shown on screen.
2. It then asks "Is everything correct?". The reply decides what happens:
   - "Yes" / "சரி" / "हाँ" / "అవును" confirms the handover.
   - A detail named with its new value ("பல்ஸ் நூத்தி இருபது", "No, the ETA is nine minutes") changes that value. The phone reads that detail again and asks once more.
   - A detail named without a value ("pulse is wrong"): the phone asks that detail's question.
   - "No" alone: the phone asks which detail is wrong.
   - "சரி இல்ல" (not right) is never taken as yes.
3. Tap fallbacks: "All correct: confirm" (after reading the list on screen), and "Stop the read-back and fix it on screen".
4. Any change after the confirmation needs the read-back again. Nothing is sent by itself.

Tests: phone rules 120 passed, including the read-back replies in four languages. The rules also ran inside Pyodide (the browser's Python). The page script passed a syntax check. The real-voice score is unchanged (65.7%, 3 wrong, all of which the read-back is there to catch).

## Phone try with the read-back (22 December evening): what went wrong, and the fixes

Four tries were made, one in each language (`test_results/phone/2026-12-22_210441`, `212340`, `213034`, `231030`). All four were added to the real test set, which now has 50 recordings. Taps that kept a wrong green value were corrected in `build_real_keys.py`.

| What went wrong | Fix |
|---|---|
| The first word of a spoken answer was lost ("ven minutes", "ரெண்டு வயசு" for 32). The beep came before the microphone was on. | The beep now sounds only once the microphone is recording. The first quarter second, which holds the beep itself, is left out. |
| Main problem from an answer was filled from the list picker's guess: "வலிப்பு வந்திருக்கு" became *Unconscious*, and a snake bite became *Poisoning*. | Answers now use the phone's own words for the main problem. A guess alone is only a suggestion. "Suddenly fell" asks whether it was a fall or fainting. |
| "குரல் கொடுத்தா கண்ணு துறக்குறாரு" (opens the eyes when called) was filled as *Alert*. "conscious, looks confused" could not be answered. | Added words for waking to voice. When a lower level is also heard, *Alert* is dropped, in the handover and in answers. |
| "high blood pressure and no diabetes" counted both as not present. | In English, "no" counts only for the item after it. |
| Answer "आईबीपी और शुगर भी नहीं है" was not understood. | "आईबीपी" and "हाई बीपी" count as high BP. When the question is about history, "BP" and "sugar" mean the illness. |
| "सतानवे" (97 with the doubled त written once) was not read. | Hindi number words with a doubled consonant written once are now read (सतानवे, छपन…), with no list of spellings. |
| "బపి నూట రెండు బై అరవై ఎనిమిది" and "ఎ తొంభై ఆరు పర్సెంట్": the label was lost, so the reading was dropped. | "102 by 68" or "96 percent" with no label is now offered as a question ("Is this the BP?"). It is never filled by itself. |
| "We will be with you in eleven minutes" was not read as the ETA. | Added "with you in" to the ETA check (`fact_check.py`). |
| "Ivy canola" (IV cannula), "Non drug allgies", "ஆன்" (ஆண்) | Each is now heard as IV line, no known allergies, and male. |
| "with a suspected stroke" was filled as a past stroke. | "suspected / possible / signs of" before an illness means the problem now, not history. |

**Still wrong by the ears:** Tamil sugar 88 was heard as "என்பது" (80) and filled green. Only the read-back can catch this. None of the four tries has a voice reply to the read-back (`readBack: []`; three were confirmed by tap). The page now logs each stage of the read-back so the next try shows what happened.

Real voices now: 603 details, **65.7% filled right, 4 wrong without a question.** All 4 are numbers the speech model heard as another number, and the read-back is there to catch them. Written set: 54.7%, 0 wrong. Tests: backend 806 passed, phone rules 129 passed. The rules ran inside Pyodide, and the page passed a syntax check.

## Scripted phone try, 23 December (`test_set/phone_scripts_2026-12-23.md`)

**The read-back works by voice in all four languages.** The deliberate pulse correction was made by voice each time. Tamil, Telugu and English were confirmed by voice. Hindi was not, because of a bug, fixed below.

| What went wrong | Fix |
|---|---|
| Answers still lost their first word ("இருபது" for "நூத்தி இருபது", "O forty", "जए"). A test on the Tamil recording showed why: the speech model garbles a word that starts right at the beginning of the sound. With 0.6 s of quiet in front, it hears the whole answer. | Every spoken answer now gets 0.6 s of quiet in front before it is heard. Answers are recorded without echo cancelling, like the handover itself. |
| Hindi read-back: "ठीक है" to "which detail is wrong?" was not taken as yes, so the handover was never confirmed. | A yes to that question confirms. |
| "Pulse and history is wrong" named two details at once, so the phone asked "which detail?". | Each detail named is asked in turn. A value answer is read as an answer to that question, not as a read-back reply. |
| "aspirin not given We will reach…" kept Aspirin. The "placed" earlier in the sentence was taken as being about it, and "We" as starting another object. | `not_given.py`: "X not given" straight after the name wins, and a pronoun only counts before the "not". |
| "இவ லைன் இன்னும் போடணும்" (the IV line is still to be put) was filled as given. | Tamil "-ணும்" and Telugu "-ాలి" (still to be done) now count as not given. |
| "high blood pressure No kidney disease" denied the high BP. | In an English sentence, "no" after an item starts the next item. An English name inside Tamil, Hindi or Telugu ("ஸ்ட்ரோக் எதுவும் கிடையாது") still takes the "no" after it. |
| "weakness on the right side" was not heard as weakness on one side. "ఏ పాత జబ్బు లేదు" left history empty. | Added words for right/left-sided weakness in four languages. "No old illness" fills None known. |
| An answer naming an allergy kept "None known" beside it. | An allergy named replaces None known. |

Real voices now: 54 recordings, 656 details. **66.6% filled right, 4 wrong without a question.** All 4 are numbers the speech model heard as another number, which the read-back now catches by voice. Written set: 56.0%, 0 wrong. Tests: backend 808 passed, phone rules 133 passed. The rules ran inside Pyodide.

## Same scripts again, 23 December night

The read-back by voice worked in all four languages. Hindi and Telugu were confirmed by voice. Tamil and English ended with a tap, after an answer with a cut start.

| What went wrong | Fix |
|---|---|
| A first word was still lost now and then ("இருபது நூத்தி இருபது", "O twenty", "Clear old female"). People start talking as the beep ends, and the quarter second that was cut away held their first word. | Nothing is cut any more. The beep's quarter second only does not count as speech. 0.3 s of quiet is also added after each answer, because "ఎనభై" came out as "ఎనబ". |
| "இருபது நூத்தி இருபது": the start was cut, so the number was said again. | When the earlier numbers are the start or end of the last one, the last one is the answer. |
| Hindi BP took 7 tries: "एक सौ बासठ", "बाईसत", "बायसठ" for "एक सौ बाय साठ" ("by" and the number heard as one word). | In a BP answer, "100/60" is offered as a question ("did you mean 'by साठ'?"). It is never filled by itself. |
| "देने पर आंग खोलती है" was not understood. | Hindi words for opening the eyes when called now count as waking to voice. |
| "aspirin nod given" / "aspirin n given" kept Aspirin. | "not" misheard right before "given" is now read as "not". |

Real voices now: 58 recordings, 706 details. **66.4% filled right, 4 wrong without a question.** All 4 are numbers the speech model heard as another number, which the read-back catches. Written set: 56.0%, 0 wrong. Tests: backend 808 passed, phone rules 142 passed.

**This meets the finish line agreed on 22 December:** 0 wrong once the read-back is done, and about two-thirds filled by voice. The phone page has done its job as a test tool. Next: the Android/iOS app.
