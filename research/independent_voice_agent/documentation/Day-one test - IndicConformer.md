# Day-one test: IndicConformer as it is, without fine-tuning

17 December 2026. Five existing recordings, read only. Pieces of 12 seconds. Run in the Linux shell on the project's M2 Mac,
4 processor cores, no GPU. "Today" is the saved result of the present fallback's first listen, run in macOS with the GPU.

| Recording | Numbers heard, today | Numbers heard, new | Time, today | Time, new |
|---|---|---|---|---|
| GH_TEST_005 Tamil, 83 s | 8 of 9 | 9 of 9 | 64.0 s | 2.6 s |
| GH_TEST_006 Tamil, 52 s | 8 of 8 | 8 of 8 | 37.5 s | 1.6 s |
| GH_TEST_010 Tamil, 63 s | 9 of 9 | 9 of 9 (*) | 85.4 s | 1.9 s |
| GH_TEST_002 Hindi, 54 s | 7 of 9 | 7 of 9 | 30.0 s | 1.2 s |
| GH_TEST_011 Hindi, 82 s | 7 of 9 | 6 of 9 | 41.8 s | 1.7 s |

(*) The script counted 8: 210 was written correctly as "இரநூத்தி பத்து", a spelling the app's number list does not have yet.

Facts that are not numbers, Tamil: 32 facts in three recordings. Clear today: 18. Clear with the new model: 30.
The list is in `test_results/indicconformer/tamil_facts_to_check.csv`. Claude made it from the transcripts; the speaker has not checked it.
(The first version of this note said "about 14 of 30" and "about 27 of 30". That was an estimate, not a count, and is replaced.)

## How to read the table
- 12 seconds was chosen after trying 8, 12 and 20 on these same recordings, and it was the best. At 8 and 20 seconds GH_TEST_005 had one wrong number.
- "Today" is only the first listen. The complete fallback also does a second listen and checks, and gets all 32 number readings in its final form (filled or first choice).
- The two times come from different set-ups, so the size of the speed gain is approximate.

## What went well
- Tamil: "female", "diabetic", "no drug allergies", "fainting", "right arm", "dextrose" and breathing rate 19 are there. Today's model lost them.
- English words inside Tamil are written in Tamil letters, close to how they sound.
- The model had never been adjusted to these recordings. The present fallback's rules had.

## What went wrong
- **Hindi BP 160/95 was written as 107/95** ("साठ" heard as "सात"). It looks believable, so it is dangerous.
- Hindi lost short stretches of speech, such as "चालीस" (40 minutes). Adding silence or changing the piece length moved the loss but did not cure it.
- Tamil BP 104/86 became 104/56 when the pieces were 8 seconds long. Every number must still be confirmed.
- "Sweating" and "insulin" were still misheard in one Tamil recording.
- The Tamil test used the model's stronger output part (RNNT); only the simpler one (CTC) was available for Hindi. That may explain part of the difference.

## Not tested
New recordings, other speakers, noise, the complete pipeline with Llama, language detection, and running in macOS itself.

## Files
Models by AI4Bharat, MIT licence. The converted files come from other people's GitHub releases; SHA-256 checked:
`AstroCut/astro-models` (Tamil, tag indicconformer-ta-v1) and `Ganesharyal24894/voicenotetaker-app` (Hindi, tag models-v1).
Before real use, convert them from AI4Bharat's own files. Script: `prototype/compare_indicconformer.py`. Results: `test_results/indicconformer/`.
Needs `pip install sherpa-onnx`.
