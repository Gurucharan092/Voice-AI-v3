# Phone test: the speech models inside a phone's browser

18 December 2026. `phone_test/serve.py` gives one page to a phone on the same Wi-Fi. The phone loads IndicConformer (Tamil or Hindi, about 200 MB)
and then works with no internet. Uses onnxruntime-web 1.31.1 (Microsoft, MIT licence), copied into `phone_test/site/`, one processor thread.

Checked in desktop Chrome with its network switched off, not yet on a phone: both languages ran, and nothing was fetched from outside.
Speed there (2-core cloud computer): 41 s of Tamil in 12 s, 73 s in 19 s, 54 s of Hindi in 13 s, 82 s in 20 s.
Texts are close to sherpa-onnx's but not identical. The compressed model is sensitive to tiny rounding, so accuracy must be judged on the phone's own texts.

Hindi is still unsafe: BP 160/95 became 107/95, and in GH_TEST_002 the 80 of 140/80 and SpO2 92 were lost.
The page shows text only. The app's present on-phone rules (`frontend/src/lib/edge`) found almost nothing in these eight Tamil and Hindi texts.

## First real phone, 18 December 2026, 00:38
iPhone (model not stated; Safari 27.2), page offline. GH_TEST_014, 41.5 s of Tamil: **all 10 numbers right, but 260 s to finish**, 6 times slower than the speech.
The same page took 11 to 12 s in Chrome on a 2-core cloud computer. Cause not known yet: Low Power Mode, Safari, or the page being paused.
Added a 10-second speed check that records where the time goes.
The first attempts failed because the Mac's firewall blocked Python.

Speed check on the same iPhone, 00:42: Low Power Mode off, page never hidden. 10 s of Tamil took 61.6 s; the model itself took 59.3 s of it.
The same clip took 2.9 s in Chrome on the cloud computer (model 2.4 s). So 96 % of the time is the model running in Safari's WebAssembly, about 25 times slower than in Chrome.
Ruled out: Low Power Mode and a paused page. Not known: whether this is Safari in general or this phone. Next: the same page in Chrome on an Android phone.

## Android phone, 18 December 2026, 00:50
Chrome 158, model not stated (Chrome hides it), 8 cores, one used. Wi-Fi was on, so offline use is not yet shown on Android.

| | iPhone, Safari 27.2 | Android, Chrome 158 |
|---|---|---|
| Speed check, 10 s | 61.6 s | 7.0 s |
| GH_TEST_014, 41.5 s | 260.5 s | 26.8 s |
| Numbers right in GH_TEST_014 | 10 of 10 | 10 of 10 (same text) |

On this Android phone the model needs about 0.65 s for each second of speech, so it can keep up while someone is speaking.
One recording, one language, one Android phone. Hindi has not been run on a phone.

## Live page, 18 December 2026
`phone_test/site/index.html`: the phone listens while the person speaks, fills in the details and asks for each one to be confirmed. Nothing is sent to a hospital.
- Speech is cut in pauses, 6 to 12 s at a time. After Stop everything is heard once more in pieces up to 20 s, and numbers that differ become questions.
- The details come from the app's own Python checks, run in the phone by Pyodide 314.0.8 (MPL-2.0). `make_rules.py` copies them from `backend/app` and changes only the copy: the four spelling fixes waiting for approval, and more spellings in `rules/phone_rules.py`.
- https with a certificate made for each run, because the microphone needs it. It also allows several processor cores. The earlier speed test is at `/<code>/speed.html`.

Six old Tamil recordings, 46 numbers: 40 agreed and right, 6 asked with the right value offered, 0 wrong without a question. The spellings were written after seeing these recordings, so this is not an accuracy figure.
Whole page in desktop Chrome with the network off and a recording as the microphone: details 1 to 1.5 s after Stop. Not yet tried on a phone.

18 December 2026, 09:05: on the Android phone (8 cores) the live page stayed at "Nearly ready". It was the first run with 4 threads; desktop tests had used 1.
4 threads did load on the cloud computer, so the cause is not proven. Changed to 1 thread (add ?threads=4 to the link to try more), with each part's state shown and a message after 3 minutes.

09:16: Start failed in airplane mode: the microphone part (mic.js) was fetched only when Start was pressed. Now fetched while loading. My desktop test had missed it.

## First free-speech test on the Android phone, 18 December 2026, 09:26
The user's own words, made-up asthma patient, 58 s of Tamil, airplane mode on the whole time. Phone model not stated (8 cores, 8 GB).
- Details ready 4.6 s after Stop. Second listen took 37 s more.
- Both listens heard every number: age 65, 15 minutes ago, BP 140/90, pulse 120 corrected to 125, SpO2 88, sugar 130, arrival 8 minutes. All filled in correctly; none wrong.
- The rules missed four things that were said and heard correctly: breathing difficulty (main problem), asthma history, oxygen mask and nebuliser given, responds when called.
  The user typed them in. Breathing difficulty was offered nowhere; "fainting or dizziness" was offered for "மயக்கமாக".
So the speech model coped with new speech; the word rules did not.

## Tap lists and Telugu, 18 December 2026
- Main problem, symptoms, history, allergies, consciousness and treatment are now lists of common choices. What was heard is pre-selected (marked •) and must still be confirmed with "Looks right", by tapping, or by typing. Numbers are unchanged.
- The Hindi model file holds 22 languages, 256 word pieces each (block 6 = Hindi, block 20 = Telugu, block 19 = Tamil). Keeping the output to Hindi's block gave the same Hindi text, so it does not cure BP 160 heard as 107.
- Telugu uses the same file, kept to block 20. No download. Not yet heard on any Telugu speech; the checks have no Telugu number words yet, so numbers are typed.
- English is not in these models.

## Second free-speech test, Tamil, 18 December 2026, 12:36
Made-up abdominal pain patient, 80 s, airplane mode, Samsung A55. Details 3.7 s after Stop.
Every number right: 32, female, 40 minutes ago, BP 120/80, pulse 94 corrected to 101, SpO2 98, sugar 170, arrival 12 minutes.
Lists lacked abdominal pain, thyroid and "pain injection". Consciousness was set to "Responds to pain" for a patient who was talking but in pain:
the AVPU label was misread. Labels changed to plain words ("Wakes only to a pinch"); abdominal pain, vomiting, fever and thyroid added.

## Graphics check, Samsung A55, 18 December 2026, 13:43
Chrome 158 has WebGPU, but requestAdapter() found no usable graphics chip. Google's browser version of Gemma 4 E2B (LiteRT-LM.js, WebGPU) cannot run in Chrome on this phone as it is.
The 2.3 GB model was not downloaded.
