# Step 4: free answer vs tap lists (Gemma 4 E2B, Mac, 18 December 2026)

Script: llm_test/run_modes.py. Results: llm_test/results/modes_2026-12-18_164223.json (free) and modes_2026-12-18_164922.json (lists, other).
5 Tamil transcripts (2 free speech, 3 scripts), 35 word details. Numbers are not scored here; they stay with the app's checks.

| Way | Right | Missed | Wrong ticks | "Not given" listed | Seconds each |
|---|---|---|---|---|---|
| Free answer (app's own instructions, like the cloud) | 21 of 35 | 14 | 3 | 1 (aspirin) | about 6.5 |
| Pick from lists | 27 of 35 | 8 | 4 | 0 | about 2.8 |
| Lists + Other | 27 of 35 | 8 | 4 | 0 | about 3.0 |

Wrong ticks with the lists: consciousness Confused / Alert for a drowsy patient, "None known" history when history was not talked about, glucose given (sugar 170 was a reading), vomiting as a second main problem.
The Other line was never used. Missed in all ways: bee sting as allergic reaction, penicillin allergy, weakness on one side, high BP, broken bone.

First attempt with Ollama's forced choices (enum schema) gave broken or empty answers; the list ways use plain JSON and keep only real list items.
Only 5 transcripts, all Tamil: a first check, not a decision.

## Proof check (same day, modes_2026-12-18_170444.json)
Gemma also copies the words that prove each tick and says what they mean; the code keeps a tick only if the words are in the transcript and the meaning fits the item (the tap page's own English patterns).

| Way | Right | Missed | Wrong ticks | Seconds each |
|---|---|---|---|---|
| Pick from lists (run again) | 27 of 35 | 8 | 4 | about 3.8 |
| Lists + proof words | 19 of 35 | 16 | 3 | about 8.3 |

Worse. Causes: Gemma's English meanings of Tamil words are often wrong (வேக "weak" -> "fast", மயக்கம் "drowsy" -> "unconscious", நீங்கி "swollen" -> "red"), it skipped the whole treatment list once, it gave allergy words as proof for "no history", and the page's English patterns are too narrow ("a lot of blood is coming" does not match "bleed"; "unconscious" matches the "conscious" pattern for Alert).
Kept for the record; not used further. The limit is Gemma E2B's Tamil, not the method of asking.
