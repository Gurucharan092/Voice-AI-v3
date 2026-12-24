"""Research only: turn IndicConformer's Tamil spellings of English words into the spellings the app's checks know.

Only whole words from this list are changed. Numbers are never touched. Seen in GH_TEST_005, 006, 010 and 012,
so a result on those four is not proof; a new recording is needed.
"""
import re

SPELLINGS = (
    (r"ஸோரி|ஸாரி", "சாரி"),
    (r"ப்ப(?=\s+(?:வந்து\s+)?(?:நூத்தி|நூற்றி))|பீபி", "பிபி"),
    (r"(?<=\s)பி(?=\s+(?:நூத்தி|நூற்றி|எண்ப|தொண்ணூ|எழுப|அறுப|ஐம்ப))", "பை"),
    (r"புல்ஸ்", "பல்ஸ்"),
    (r"ஸ்போ\s+டூ|எஸ்பிஓ\s+டு(?:\s+நூ)?", "எஸ்பிஓ டூ"),
    (r"எண்(?=\s+எண்ப)", ""),  # false start: "எண் எண்பத்தி எட்டு"
)


def normalise(text: str) -> str:
    for pattern, word in SPELLINGS:
        text = re.sub(rf"(?<!\S)(?:{pattern})(?!\S)", word, text)
    return re.sub(r"\s+", " ", text).strip()
