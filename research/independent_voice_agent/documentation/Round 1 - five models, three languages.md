# Round 1: five ready-made models, lists method (Mac, 20 December 2026)

Script: llm_test/run_modes.py --all --lists-only. Cases: llm_test/cases_all.json (Tamil 8, Hindi 2, English 5; no Telugu yet).
Results: llm_test/results/modes_2026-12-20_*.json. Answer keys not yet confirmed by Guru: results are provisional.
English transcripts are Faster-Whisper small (no English phone model yet); Tamil and Hindi are the phone model (IndicConformer).

| Model | Tamil right (of 57) | Hindi (of 14) | English (of 32) | Total (of 103) | Wrong ticks | "Not given" listed | Seconds each (Mac) |
|---|---|---|---|---|---|---|---|
| Gemma 4 E4B (6.6 GB) | 48 | 13 | 31 | 92 | 13 | 0 | 3.7 |
| Qwen3.5 4B (3.3 GB) | 45 | 14 | 31 | 90 | 18 | 2 | 6.1 |
| Gemma 4 E2B (~3 GB) | 42 | 12 | 31 | 85 | 15 | 0 | 3.2 |
| Qwen3.5 2B (1.9 GB) | 26 | 6 | 28 | 60 | 129 | 2 | 4.2 |
| BharatGPT-3B-Indic (2.2 GB) | 0 (3 broken answers) | 0 | 23 | 23 | 4 | 0 | 3.1 |

Patterns seen in every good model: "Broken bone" missed almost every time; "None known" history ticked when history was not talked about.
Gemma E4B ticks "Weakness on one side" in 6 cases where it was not said. Qwen3.5 4B listed aspirin and a painkiller that were said NOT to be given.
Telugu not tested. Hindi has only 2 cases.

## Hindi, 5 more recordings (Guru's own scripts, 20 December), modes_2026-12-20_23*.json
Hindi now 7 cases, 36 details.

| Model | Hindi right (of 36) | Wrong ticks | "Not given" listed as given |
|---|---|---|---|
| Gemma 4 E4B | 27 | 12 | 1 (IV line) |
| Gemma 4 E2B | 26 | 18 | 1 (IV line) |
| Qwen3.5 4B | 26 | 13 | 2 (IV line, aspirin) |

All three missed the fits (जटके, misheard), the sleeping-pill overdose and the vomiting of blood (खून heard as कून), and all three listed the IV line that the paramedic said could NOT be put in.
E4B and Gemma E2B marked the unresponsive overdose patient wrongly (E2B: "Alert and talking"). E2B and Qwen ticked Diabetes when the paramedic said "no diabetes".

Safety gap in the live app (not changed): app/utils/not_given.py finds nothing in "IV लाइन लगाने की कोशिश की लेकिन नहीं लगा पाए" (spelled इव लाइन) or "हमने आसप्रीन नहीं दिया" (aspirin misheard). English and Tamil examples still work.

Telugu: all 5 recordings came out empty. The Hindi model file (models/indicconformer-hi) was exported for Hindi only; every other language block gives no output. Telugu needs its own IndicConformer Telugu model (not downloaded; needs Guru's approval).

## All four languages, 21 December 2026 (25 transcripts: Tamil 8, Hindi 7, Telugu 5, English 5; modes_2026-12-21_*.json)

| Model | Right (of 149) | Wrong ticks | "Not given" listed as given | Seconds each (Mac) |
|---|---|---|---|---|
| Gemma 4 E4B (6.6 GB) | 125 (84%) | 32 | 2 | 3.5 |
| Qwen3.5 4B (3.3 GB) | 120 (81%) | 44 | 5 | 5.9 |
| Gemma 4 E2B (~3 GB) | 118 (79%) | 39 | 2 | 3.0 |

Telugu transcripts are almost word-perfect, yet every model listed the IV line in TE-1 ("tried but could not"), missed the fits or the overdose, and Gemma E2B / Qwen ticked Diabetes after "no diabetes".
The app's own "not given" check now catches TE-1's IV line and TE-5's aspirin, so those two are removed before the paramedic sees them.
Conclusion: no ready-made small model is clean in any Indian language; English is nearly solved. Next: round 2 (a trained list picker).
