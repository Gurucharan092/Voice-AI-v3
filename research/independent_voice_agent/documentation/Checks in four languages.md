# Checks in four languages (numbers, "sorry" corrections, "not given")

Audit script: checks_audit/audit.py (reads the app's checks and the phone rules on every recording we have, changes nothing).
Backup of the files before the changes: checks_audit/backup_2026-12-20/ (SHA256SUMS inside).

## 20 December 2026, before and after the fixes (numbers: right / asked with the right value offered / WRONG and not asked / not heard)

| Language | Before | After | "Not given" caught, before -> after |
|---|---|---|---|
| English (5 recordings, 34 numbers) | 34 / 0 / 0 / 0 | 34 / 0 / 0 / 0 | 1 of 1 -> 1 of 1 |
| Tamil (8, 60 numbers) | 51 / 3 / 2 / 4 | 53 / 3 / 1 / 3 | 2 of 3 -> 3 of 3 |
| Hindi (7, 51 numbers) | 21 / 11 / 3 / 16 | 22 / 17 / 2 / 10 | 0 of 2 -> 2 of 2 |
| Telugu (5, 36 numbers) | no checks at all | 31 / 3 / 1 / 1 | none -> 2 of 2 |

Left over: the remaining WRONG ones are the speech model mishearing (Hindi 160 as 107, 28 as 88; Tamil arrival 9 as 30); most Hindi "not heard" are sections the speech model lost.

## What changed in the app (all 753 old tests still pass; new tests in backend/tests/test_checks_four_languages.py)
- number_words.py: Tamil tens joined with a vowel unit (இருபத்தஞ்சு 25, அறுபத்தஞ்சி 65, தொண்ணூற்றெட்டு 98); Hindi spellings without the nasal dot or with a short vowel (पैतीस 35, चौवालिस 44), with a check that no two Hindi numbers fold alike; a misheard पच्चाईस is suggested as 25, not 50.
- not_given.py: IV line as इव लाइन / इवी / இவ லைன்; aspirin as आसप्रीन / एस्पिरिन; fluids as फ्लूइड / ஃப்ளூயிட்; "लगाने की कोशिश की लेकिन नहीं लगा पाए" (tried, could not); "लगाने" (to put) is no longer read as "put".
- fact_check.py: Hindi BP written ब्प / दप / डी पी, "by" written ब / बता (always confirmed), breathing rate गतिी, SpO2 written स्प टू / स्पो ट / एसपी होट.
- phone_rules.py (research phone page): a number guessed from a misheard word is always a question.

## Telugu, same day
- Telugu speech model: IndicConformer Telugu (AI4Bharat, MIT), ONNX by OpenVoiceOS, revision d952dec2a1d256a1569cdfc9a9615cba05a1a2e3, models/indicconformer-te/model.int8.onnx (138 MB, SHA-256 d615acec...0b1c). The words came out very well on all 5 recordings.
- The one WRONG Telugu number: TE-3 BP heard as 97/60 in both listens; the script says 95/60. Ask the Telugu speaker which they said. The one not heard: age 35 written "ముప్పై అయఐదు".
- number_words.py: Telugu number words (ఒకటి ... తొంభై, నూట, వంద). A lone "ఒక" is "a"; "నూట" (hundred-and) followed by a misheard word is no longer read as 100 (same for Tamil நூற்றி).
- fact_check.py: Telugu labels (బిపి/బీపీ, పల్స్, రెస్పిరేటరీ రేటు, ఎస్పిఓటు, షుగర్), బై between BP numbers, సంవత్సరాల (age), నిమిషాల క్రితం (onset), నిమిషాల్లో (arrival), సారీ / కాదు (corrections), male/female words, "అలర్జీ ఏమీ లేదు" (no allergies).
- not_given.py: ఇవ్వలేదు, వేయలేదు, పెట్టలేదు, కుదరలేదు, "ట్రై చేస్తాం కానీ కుదరలేదు"; treatments in Telugu letters (యాస్పిరిన్, ఐవి లైన్, ఆక్సిజన్, ఫ్లూయిడ్ ...). "లేదు" alone (no allergy, no diabetes) is never a denied treatment.
- Phone page: Telugu now loads its own model (site/engine.mjs; serve.py serves models/indicconformer-te). site/rules.zip rebuilt with the new checks. The waiting spelling proposal (prototype/proposed_app_fixes) was updated so it still applies; its Tamil joined-tens part is now in the app.
- Tests: 780 passed (753 before + 27 new in backend/tests/test_checks_four_languages.py).

## 21 December 2026
- Approved and applied: the waiting Tamil spelling fixes (பனிரெண்டு 12, இரநூறு 200, "pulse rate" is pulse, நிமிஷத்துக்குள் is arrival, ஆக்சிஜன் with ச). Backup: checks_audit/backup_2026-12-21_before_tamil_fixes/. Tamil now 55 right, 3 asked, 1 wrong (speech model heard arrival 9 as 30), 1 not heard.
- New safety rule: a hundreds number followed straight by a lone unit ("one hundred one two", 112 misheard) is left as words, so the field is asked, never read as 101.
- English phone speech model (approved): NVIDIA Parakeet TDT-CTC 110M, licence CC-BY-4.0, int8 exports from the sherpa-onnx releases (SHA-256 checked; CREDITS in each folder).
  models/parakeet-en (CTC head, 132 MB) and models/parakeet-en-tdt (TDT transducer, 136 MB). On the 5 English recordings the TDT one is better: 28 of 34 numbers right before the new rule (CTC 24).
  Both take about 1 second for 50 seconds of speech on the Mac's Linux tool. Words are mostly right but one dangerous slip: "no known drug allergies" came out as "known drug allergies" in GH_TEST_001; the paramedic must check allergies.
  The phone page cannot run the TDT model yet (it needs a TDT decoder in engine.mjs). Results: test_results/parakeet/.
- Tests: 785 passed.
