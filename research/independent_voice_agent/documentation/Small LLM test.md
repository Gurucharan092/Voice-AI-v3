# Small local LLMs on the phone's Tamil transcripts, 18 December 2026

`llm_test/run.py`, run by the user on his Mac with Ollama. Five Tamil transcripts written by IndicConformer (two in his own words, three scripted),
the app's own instructions to the model, and the app's own checks. The model read the Tamil text directly. Answers in `llm_test/results/`.

| Model | Size on the Mac | Numbers right, by the model (of 38) | Time per transcript | Main problems |
|---|---|---|---|---|
| Gemma 4 E2B (Unsloth Q4_K_M, text only) | about 3.1 GB | 29 | 6 to 14 s | missed every "sorry" correction (4 of 4); invented a breathing rate twice; one wrong sex; listed aspirin that was NOT given |
| Qwen3 1.7B | 1.4 GB | 24 | 5 to 16 s | invented medicines (epinephrine, albuterol, "hikapaa") |
| Qwen3 4B | 2.5 GB | 9 | 29 to 52 s | empty answers for 3 of 5 |
| Llama 3.2 3B (today's fallback) | already there | 22 | 27 to 72 s | invented fentanyl 7 mg, pantoprazole, epinephrine 4 mg, diabetes |

Words other than numbers, Gemma 4 E2B, judged by Claude against what was said: about 21 of 30 facts right (asthma, oxygen mask and nebuliser, thyroid, sulfa,
bee sting, slurred speech, confused). Wrong or missing: stroke weakness written as "pain", high BP history missed, penicillin missed, IV line missed twice,
"vomiting" put under treatment, "car accident" under history, "throat pain" as main problem.
The app's "not given" check removed the aspirin. Its other checks cannot verify English answers against Tamil text, so they mark them "not heard".

Conclusion: Gemma 4 E2B is the only candidate. Its answers can pre-select the tap lists, never fill them in. Numbers stay with the phone's own checks,
which had all of them right in both free tests. Not yet run on a phone.
