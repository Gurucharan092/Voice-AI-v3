# GH_TEST_012: first new Tamil recording

17 December 2026. Made-up stroke patient, 73 s. Script, answers and the 12-second setting were saved before recording.
The speaker is not confirmed, so count it as the same voice as before. One recording is not an accuracy figure.

| | Today's fallback (macOS) | IndicConformer (Linux shell on the same Mac) |
|---|---|---|
| Numbers in the first listen | 10 of 10 | 10 of 10 |
| First listen | 48.0 s | 2.3 s |
| Second listen, in English | 15.8 s | not run |
| Llama | 9.9 s | 10.3 s |
| Complete run | 75.0 s | not measured. Estimate with second listen: about 28 s |

## After the app's checks
- Today: every number in the right field, pulse 88 with 78 kept as the corrected value. All marked "please confirm". Sex was left as a question.
  Slurred speech and the drooping mouth were missed. The allergy became "sulfur" instead of sulfa.
- New words put straight into Llama and the checks, with no second listen: pulse **78** (wrong, should be 88); BP, breathing rate and SpO2 offered as questions only.
  Llama also suggested things nobody said (left arm pain, chest pain, diabetes, oxygen). The checks did not fill them in, but did show them as options.
- New words with the spelling list (`prototype/spellings.py`) and today's second listen, rules only, no Llama: all numbers right, sex male.
  The spelling list was written after seeing this recording, so this shows the cause, not proof. In GH_TEST_005 the sugar reading 46 was still left empty.

## Fault found in the live app, not caused by the new model
The speaker said aspirin was NOT given. Today's fallback listed aspirin under treatment given, marked "please check".
The checks have no rule for "not given". With "We did not give aspirin" and aspirin in Llama's answer, aspirin is accepted as certain, in English too.
Fixed the same evening with the owner's approval: `backend/app/utils/not_given.py`, tests in `backend/tests/test_not_given.py`.

Data: `test_results/indicconformer/GH_TEST_012.json` and `GH_TEST_012_with_today.json`.
