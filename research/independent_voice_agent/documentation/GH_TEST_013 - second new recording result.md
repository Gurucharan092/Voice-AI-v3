# GH_TEST_013: second new Tamil recording

17 December 2026. Made-up bee sting patient, 69 s, recorded in the live app (draft HD-234F9BFBA1), so both models heard the same file.
Script, answers, 12-second setting and spelling list were fixed before recording. The speaker is not confirmed.

SpO2 in the script is 97 corrected to 91. All five listens (two of today's, three settings of the new model) heard 94 corrected to 98,
so it was probably spoken that way. The speaker must confirm. The counts below use 94 and 98.

| | Today's first listen | New, 12 s (the fixed setting) | New, 8 s | New, 20 s |
|---|---|---|---|---|
| Numbers written correctly, of 10 | 9 | 8 | 10 | 10 |
| Wrong or lost | arrival 9 lost ("one minute") | arrival 9 became 30; BP 94 garbled | none | none |
| Time | 43.5 s | 2.6 s | 1.9 s | 2.3 s |

Counted by reading the transcripts. The script's automatic count is lower, because the app's number list does not know
"இருபத்தஞ்சு / இருபத்தஞ்சி" (25) and "பனிரெண்டு" (12).

**The fixed setting did not pass.** Arrival 30 instead of 9 looks believable and would not be noticed.
It depends on where the recording is cut. GH_TEST_005 showed the same (BP 104/86, 104/56 or 104/6).

## Idea to test next, not proven
Listen three times, with pieces of 8, 12 and 20 s (about 7 s in all), and flag every number on which they disagree.
In 005 and 013 the wrong numbers would have been flagged. The idea came from these recordings, so it needs new ones.

## Faults found in the live app
1. The "not given" check added the same evening said "oxygen was NOT given" for "Oxygen Pottage, Sorry, I didn't put the IV line". Fixed, with tests.
2. Sugar was offered as 100 or 112, because "பனிரெண்டு" is not in the number list. Not changed.
3. "ஆக்சிஜன் போட்டாச்சு" (oxygen given) was not picked up; only the spelling ஆக்ஸிஜன் is known, and Llama left it out. Not changed.

## The idea, tried on the five Tamil recordings we have (`prototype/three_listens.py`)
38 numbers. Three listens (5 to 8 s in all): 32 agreed and right, 6 asked with the right value among the options, 0 wrong without a question.
Only the 12-second cut: 35 right, 1 asked, 1 not heard, 1 wrong without a question.
The idea and some number spellings came from these same recordings, so this is not proof. Locked for GH_TEST_014; pass mark saved with its answers.
