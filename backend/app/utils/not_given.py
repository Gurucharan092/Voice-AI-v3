"""Finds treatments the speaker said were NOT given, in English, Hindi, Tamil and Telugu. Plain rules, no AI.

GH_TEST_012: "ஆஸ்பிரின் கொடுக்கல" (aspirin not given) came out as the treatment "aspirin". A hospital that believes it
may hold back a medicine the patient still needs, and "oxygen" wrongly listed also changes the NEWS2 score.
Such a treatment is never listed as given. When it is not clear, the paramedic decides.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

from app.schemas.handover import FieldResult, FieldStatus

# name -> (how it may be written in the answer, how it may be said)
TREATMENTS = {
    "aspirin": (r"aspirin|ecosprin|disprin", r"\b(?:aspirin|ecosprin|disprin)\b|[एऐ]स्[पप्]\S*रिन|(?<!\S)[एऐआअ]स्?प(?:्|ि)?र[िी]न\S*|[ஆஅ]ஸ்ப[ிெ]\S*ரின்?|(?<!\S)(?:యా|ఆ|అ)స్ప\S*రిన్\S*"),
    "oxygen": (r"oxygen|\bo2\b", r"\b(?:oxygen|oxigen)\b|(?:ऑ|ओ|आ|अव)क्स\S*|[ஆஅ]க்[ஸசி]\S*[ஜச]\S*ன்?|ఆక్స\S*జన్\S*"),
    "nebulizer": (r"nebul", r"\bnebuli\w*|नेब\S*|நெபு\S*|నెబ్?[యుూ]\S*"),
    "dextrose": (r"dextrose|\bglucose", r"\bdextrose\b|\bglucose\s+(?:drip|iv|injection)|डे?क्स्?ट्?रो\S*|(?:டெக்[ஸஷ]|தேக்ஷ்|டேக்ஷ்)\S*"),
    "IV line": (r"\biv\b|cannula|intravenous", r"\biv\b(?:\s+(?:line|access|cannula))?|\bi\.v\.?|\bcannula\w*|आई\s*वी(?:\s*लाइन)?|(?<!\S)(?:इव\s*लाइन|इवी|आईवी)|(?:ஐ\s*வி|அய்வி|ஐவி)(?:\s*லைன்)?|(?<!\S)இவ்?\s*லைன்|(?<!\S)ఐ\s*వ[ిీ](?:\s*లైన్\S*)?"),
    "fluids": (r"fluid|saline|\bdrip", r"\b(?:fluids?|saline|drip)\b|सलाइन|ड्रिप|(?<!\S)फ्ल[ुू]\S*|சலைன்|ட்ரிப்ஸ்?|(?<!\S)ஃப்ள[ுூ]\S*|(?<!\S)ఫ్లూ\S*|సెలైన్"),
    "painkiller": (r"pain\s*-?\s*(?:killer|relief|medic)|analges|morphine|tramadol|fentanyl",
                   r"\bpain\s*-?\s*(?:killers?|relief|medic\w*)\b|\b(?:morphine|tramadol|fentanyl)\b|पेन\s*किलर|दर्द\s*की\s*(?:दवा\S*|गोली)|பெ[யை][ினி]?\S*\s*கி[லளழீ]\S*|பெயின்கி\S*|வலி\s*மாத்திர\S*|பெண்கள்(?=\s*,?\s*(?:கொடு|குடு))|పెయిన్\s*కిల్ల\S*|నొప్పి\s*(?:ఇంజెక్షన్|మందు|టాబ్లెట్)\S*"),
    "paracetamol": (r"paracetamol|dolo\b|crocin", r"\b(?:paracetamol|dolo|crocin)\b|पै?रासिटामो\S*|பாராசி\S*|பாரசி\S*|పారాసి\S*"),
    "insulin": (r"insulin", r"\binsulin\b|[इ]ं?न्?सु\S*लिन|இன்சு\S*ன்?|ఇన్సులిన్\S*"),
    "adrenaline": (r"adrenalin|epinephrine", r"\b(?:adrenalin\w*|epinephrine)\b|एड्रि?ना\S*|அட்ரின\S*|అడ్రిన\S*"),
    "splint": (r"splint", r"\bsplint\w*|स्प्लि\S*|ஸ்ப்?[ிி]?[ளர][ிீ]?\S*ட்\S*|స్ప్లింట్\S*"),
    "bandage": (r"bandag|dressing", r"\b(?:bandag\w*|dressing)\b|पट्टी|बैंडेज|பே[ண்ன]+டே\S*|బ్యాండే\S*|డ్రెస్సింగ్\S*"),
    "tourniquet": (r"tourniquet", r"\btourniquet\b|टूर्निके\S*|டூர்னிக\S*"),
    "neck collar": (r"collar", r"\bcollar\b|कॉलर|காலர்|కాలర్"),
    "CPR": (r"\bcpr\b|compressions", r"\bcpr\b|\bchest\s+compressions\b|सी\s*पी\s*आर|சி\s*பி\s*ஆர்|சிபிஆர்|సీపీఆర్"),
}

# --- English ---
_NOT = r"(?:(?:(?:did|do|does|have|has|had|was|were|is|are|could|would|should)\s+)?not(?!\s+only\b)|cannot|never|unable\s+to|yet\s+to|(?:did|do|does|have|has|had|could|ca|can|was|were|is|are|would|wo|should)n\s?['’]?t)"
_SMALL = r"(?:(?:been|be|being|yet|able|to|even|actually|really|have|still|also|manage|managed|ever|currently|him|her|them|the\s+patient)\s+){0,3}"
_GIVE = r"(?:giv(?:e|en|ing)|administ\w+|start(?:ed|ing)?|put|plac(?:e|ed|ing)|us(?:e|ed|ing)|appl(?:y|ied|ying)|insert(?:ed|ing)?|receiv(?:e|ed)|push(?:ed)?|secured?|establish(?:ed)?|get|got|take|taken|on)"
_GAVE = r"(?:given|gave|giving|administered|started|put|placed|used|applied|inserted|received|pushed|secured|established|got)"
_BLOCK = r"(?:but|then|however|instead|after|until|because|since|despite|though|so|when|before|except|now|later)"
_EN_BEFORE = re.compile(rf"\b{_NOT}\s+{_SMALL}{_GIVE}\b(?P<mid>(?:\s+(?!{_BLOCK}\b|{_GAVE}\b)[\w'%-]+){{0,5}})\s+$", re.I)
_EN_DIRECT = re.compile(r"\b(?:no|without|refus(?:ed|ing|es)|declin(?:ed|ing|es)|withheld|withholding|skipped)\s+(?:(?:any|the|an?|extra|further|more|to\s+take|to\s+have|supplemental)\s+){0,2}$", re.I)
_EN_AFTER = re.compile(
    rf"^\s*,?(?:\s+(?!{_BLOCK}\b|{_GAVE}\b)[\w']+){{0,3}}?\s+(?:{_NOT}\s+{_SMALL}(?:giv(?:e|en)|administ\w+|start(?:ed)?|put|placed?|used?|appl(?:y|ied)|insert(?:ed)?|done|receiv(?:e|ed)|push(?:ed)?|secured?|yet\b|possible)"
    r"|refused|declined|withheld|failed|unsuccessful|skipped)\b", re.I)
_EN_GAVE_BEFORE = re.compile(rf"\b{_GAVE}\s+(?:(?!{_BLOCK}\b)[\w'%-]+\s+){{0,5}}$|\b(?:with|on)\s+$", re.I)
_EN_GAVE_AFTER = re.compile(r"^\s*(?:mg|ml|\d+\s*(?:mg|ml|milligrams?|litres?|liters?)?)?\s*(?:line\s+)?(?:(?:has|have|had|is|was|were|already|now|just|been|being)\s+){0,3}(?:given(?!\s+(?:the|his|her|their|a|that|allerg))|administered|started|placed|applied|inserted|in\s+place|secured|running)\b", re.I)

# --- Hindi, in Hindi and in English letters ---
_HI_NO = r"(?:नहीं|नही|नहि|\bnahi+n?\b)"
_HI_VERB = r"(?:दि[यएा]\S*|दी\S*|दे\S*|लग\S*|चढ़?\S*|कि[याए]\S*|कर\s*पा\S*|हु[आईए]\S*|शुरू|डाल\S*|रख\S*|मिल\S*|di(?:ya|ye)?\b|de\b|dee\b|lag\w*|kiy?a\b|hu[ai]\b|shuru\b|daal\w*|mila\b|chadha\w*)"
_HI_DONE = r"(?:दि[यएा]\S*|दी\S*|लगा(?!ने)\S*|चढ़?ा(?!ने)\S*|कि[याए]\S*|शुरू|डाल(?!ने)\S*|diya\b|diye\b|di\b|laga(?!ne)\w*|kiy?a\b|shuru\b|daala?\b)"
_ALLERGY = r"(?:allerg|एलर्जी|अलर्जी|எலர்ஜி|அலர்ஜி|அல்லர்ஜி|అలర్జీ|అలెర్జీ)"
_HI_AFTER = re.compile(rf"^,?(?:\s+(?!{_HI_DONE}|{_ALLERGY})[^\s,]+){{0,3}}?\s+{_HI_NO}\s+(?:(?!है|hai)[^\s,]+\s+)?{_HI_VERB}"
                       rf"|^\s+(?:[^\s,]+\s+)?{_HI_DONE}\s+{_HI_NO}(?!\s*,?\s*{_HI_NO})|^\s+{_HI_NO}\s*(?:है|hai)?\s*(?:,|$)|^\s+(?:के\s+|ke\s+)?(?:बिना|bina\b)"
                       rf"|^(?:\s+[^\s,]+){{0,3}}?\s+(?:कोशिश|koshish)(?:\s+[^\s,]+){{0,4}}?\s+(?:लेकिन|पर|मगर|\bpar\b|\blekin\b)\s+(?:[^\s,]+\s+)?{_HI_NO}", re.I)
_HI_WITHOUT = re.compile(r"(?:बिना|\bbina)\s+$", re.I)
_HI_GAVE_AFTER = re.compile(rf"^(?:\s+(?!{_HI_NO})[^\s,]+){{0,2}}?\s+{_HI_DONE}(?!\s+{_HI_NO})", re.I)

# --- Tamil, in Tamil and in English letters. "கொடுக்கலாம்" (can give) is not "கொடுக்கல" (did not give) ---
# "இவ லைன் இன்னும் போடணும்" (the IV line is still to be put, phone try of 23 December): "-ணும்" is not done yet
_TA_NO = (r"(?:(?:கொடுக்க|குடுக்க|போட|வைக்க|வெக்க|பண்ண|செய்ய|ஆரம்பிக்க|ஏத்த|தர|கட்ட)(?:வே)?(?:ல(?!ா)[^\s,.]*|வில்ல[^\s,.]*|\s*(?:முடியல|முடியவில்ல|இல்ல|மாட்ட)[^\s,.]*)"
          r"|(?:கொடுக்க|குடுக்க|போட|வைக்க|வெக்க|பண்ண|ஏத்த|கட்ட)(?:ணும்|னும்|வேணும்|வேண்டும்)"
          r"|\b(?:k[ou]duk+a|po+da|vaik+a|panna|seyya|aarambikka|thara|kat+a)(?:la(?!a?m)\w*|villai|\s*(?:mudiyala\w*|mudiyavillai|illa\w*))\b)")
_TA_DONE = r"(?:கொடுத்[^\s,]*|குடுத்[^\s,]*|போட்ட[^\s,]*|போட்டு[^\s,]*|வச்ச?[ிு][^\s,]*|வெச்ச?[ிு][^\s,]*|பண்ணி[^\s,]*|கட்டி[^\s,]*|ஏத்தி[^\s,]*|ஆரம்பிச்[^\s,]*|\bk[ou]du?th?t?[uo]\w*|\bpot+[aiu]\w*|\bvachi\w*|\bpanni\w*)"
_TA_AFTER = re.compile(rf"^,?(?:\s+(?!{_TA_DONE}|{_ALLERGY})[^\s,]+){{0,3}}?\s+{_TA_NO}|^\s+(?:இல்லா\S*|illaama\w*)"
                       # "ஆக்சிஜன் போட ட்ரை பண்ணோம் ஆனா முடியல": tried, but could not
                       rf"|^(?:\s+[^\s,]+){{0,3}}?\s+(?:ட்ரை|ட்ரய்|முயற்சி|\btry)\S*(?:\s+[^\s,]+){{0,3}}?\s+(?:ஆனா|ஆனால்|\baana)\S*\s+(?:[^\s,]+\s+)?(?:முடியல\S*|முடியவில்ல\S*|\bmudiyala\w*|{_TA_NO})", re.I)
_TA_GAVE_AFTER = re.compile(rf"^(?:\s+(?!{_TA_NO})[^\s,]+){{0,2}}?\s+{_TA_DONE}", re.I)

# --- Telugu. "ఇవ్వలేదు" (did not give) is not "అలర్జీ ఏమీ లేదు" (no allergy): only a verb with "లేదు" counts ---
_TE_NO = r"(?:(?:ఇవ్వ|వేయ|వెయ్య|పెట్ట|చేయ|ఎక్కించ|వాడ|ఇచ్చ)(?:లేదు|లేదండి|లేకపోయ\S*)|కుదరలేదు|వీలు\s*కాలేదు|(?:ఇవ్వ|వేయ|పెట్ట|ఎక్కించ)ాలి)"
_TE_DONE = r"(?:ఇచ్చా\S*|ఇచ్చి\S*|ఇస్తున్నా\S*|ఇస్తున్నం|వేశా\S*|వేసా\S*|వేసి\S*|పెట్టా\S*|పెట్టి\S*|చేశా\S*|చేసా\S*|చేశం|చేసం|ఎక్కించా\S*)"
_TE_AFTER = re.compile(rf"^,?(?:\s+(?!{_TE_DONE}|{_ALLERGY})[^\s,]+){{0,3}}?\s+{_TE_NO}"
                       rf"|^(?:\s+[^\s,]+){{0,3}}?\s+(?:ట్రై|ప్రయత్న\S*)(?:\s+[^\s,]+){{0,3}}?\s+(?:కానీ|కాని)\s+(?:[^\s,]+\s+)?(?:{_TE_NO}|కుదర\S*)", re.I)
_TE_GAVE_AFTER = re.compile(rf"^(?:\s+(?!{_TE_NO})[^\s,]+){{0,2}}?\s+{_TE_DONE}", re.I)

_SORRY = re.compile(r"\b(?:sorry|correction|actually|scratch\s*that|no\s*,?\s*wait)\b|सॉरी|सारी|माफ|சாரி|ஸாரி|ஸோரி|సారీ|సారి", re.I)
# "not given at first, but now given": the same treatment, so no other name may stand in between
_LATER_GIVEN = re.compile(
    r"\b(?:but|now|later|then|sorry|actually)\b[\s,]+(?:(?:now|later|then|finally|just|it|was|is|has|have|been|we|they|i)\s+){0,5}(?:given\b|gave\s+(?:it|him|her|\d)|gave\s*(?:[,.]|$))"
    rf"|(?:अब|बाद\s*में|सॉरी|\bab\b|இப்ப\S*|அப்புறம்|சாரி|\bippo\w*|ఇప్పుడు|తర్వాత|సారీ)[\s,]+(?:[^\s,]+\s+)??(?:{_HI_DONE}|{_TA_DONE}|{_TE_DONE})", re.I)
# After "sorry" only small words may stand before the "not given". GH_TEST_013: "Oxygen Pottage, Sorry, I didn't put the IV line"
# is about the IV line, and "சாரி இவ லைன் போடல" is too, although its name was misheard.
_AFTER_SORRY = re.compile(
    rf"^[\s,]*(?:(?:it|that|this|was|is|i|we|they|no|அது|இன்னும்|வந்து|वो|वह|अभी|तक|woh|abhi)[\s,]+){{0,3}}?"
    rf"(?:{_NOT}\s+{_SMALL}(?:giv(?:e|en)|administ\w+|start(?:ed)?|put|placed?|used?|appl(?:y|ied)|insert(?:ed)?|done)\b|{_HI_NO}\s+{_HI_VERB}|{_TA_NO}|{_TE_NO})", re.I)
# What may follow "aspirin we did not give ...". Anything else is the thing that was not given.
_NO_OBJECT = re.compile(r"\s*(?:$|[,.]|(?:him|her|them|it|that|yet|because|since|as|due|and|but|so|to|for|on|in|till|until|now|then|today|earlier|initially|(?:the\s+)?patient)\b)", re.I)
_JOIN = re.compile(r"\b(?:and|or|nor|also|both|aur|ya|dono|rendum)\b|और|या|दोनों|भी|ரெண்டும்|இரண்டும்|அல்லது|மற்றும்|கூட|మరియు|ఇంకా|ఇంక|కూడా|లేదా|,", re.I)
_END = re.compile(r"[.;!?।\n](?!\d)")
# "Something was not given", whatever it was: only verbs that are about treatment
_ANY = re.compile(rf"\b{_NOT}\s+{_SMALL}(?:giv(?:e|en|ing)|administ\w+|appl(?:y|ied)|insert(?:ed)?)\b(?:\s+[\w'-]+){{0,4}}"
                  rf"|(?:[^\s,.;।]+\s+){{0,2}}{_HI_NO}\s+(?:दि[यए]\S*|दी\S*|लगा\S*|चढ़ा\S*|diya\b|di\b|lagaya\b)|(?:[^\s,.;]+\s+){{0,2}}{_TA_NO}|(?:[^\s,.;]+\s+){{0,2}}{_TE_NO}", re.I)


def denies_giving(words: str) -> bool:
    """"பெண்கள் கொடுக்கல": the words themselves say that it was not given."""
    return bool(re.search(_TA_NO, words, re.I) or re.search(rf"{_HI_NO}\s+{_HI_VERB}", words, re.I))


def _mentions(said: str, text: str) -> Iterable[tuple[str, str, str, str]]:
    """(words before, the treatment, words after, up to the end of the sentence) and what follows it."""
    for m in re.finditer(said, text, re.I):
        start = max((e.end() for e in _END.finditer(text, 0, m.start())), default=0)
        end = _END.search(text, m.end())
        stop = end.start() if end else len(text)
        after = re.sub(r"^[^\s,.;]+", "", text[m.end():stop])  # the rest of the same word: "ஆஸ்பிரின்" + "கூட"
        if re.match(rf"\s*\S{{0,6}}\s*{_ALLERGY}", after, re.I) or re.match(r"\s+(?:level|saturation|sat\b|அளவு)", after, re.I):
            continue  # "aspirin allergy", "oxygen level"
        yield text[start:m.start()], m.group(0), after, text[stop:stop + 60]


def _about_this(m: re.Match[str], after: str, name: str) -> bool:
    """False when the "not given" in `m` is about something else than `name`."""
    others = "|".join(said for _, said in TREATMENTS.values() if not re.search(said, name, re.I))
    words = m.group(0)
    if re.search(rf"{others}|\band\b", words, re.I):  # "aspirin and oxygen not given" is one list; "oxygen is there IV line not placed" is not
        between = re.split(rf"{_NOT}\s|{_HI_NO}|{_TA_NO}|{_TE_NO}", words, flags=re.I)[0]
        between = _JOIN.sub(" ", re.sub(others, " ", between, flags=re.I))
        if re.sub(r"\b(?:was|were|is|are)\b|[\s,.]+", "", between, flags=re.I):
            return False
    if not re.search(_NOT, words, re.I):
        return True  # Hindi and Tamil put the treatment before the verb
    tail = after[m.end():]
    # "we did not give him aspirin" names another object; "aspirin not given We will reach..." starts a new sentence (phone try, 23 December)
    if re.search(r"\b(?:i|we|they|he|she)\b", re.split(_NOT, words, maxsplit=1, flags=re.I)[0], re.I) and not _NO_OBJECT.match(tail):
        return False
    return not re.match(rf"\s+(?:(?:the|an?|any|some|his|her|him)\s+){{0,2}}(?:{others})", tail, re.I)


def _read(before: str, name: str, after: str, following: str) -> tuple[bool, bool, str]:
    """(said to be given, said to be not given, the words)"""
    # "We have placed an IV line and aspirin not given": the "placed" before is about the IV line (phone try, 23 December)
    direct_no = re.match(r"[\s,]*(?:(?:was|were|is|are|has|have|been)\s+)*(?:not|never)\s+(?:yet\s+)?(?:been\s+)?(?:giv|administ|start|plac|put|appl|insert)", after, re.I)
    first = bool(_EN_GAVE_BEFORE.search(before) and not _EN_BEFORE.search(before)) and not direct_no
    gave = first or any(p.search(after) for p in (_EN_GAVE_AFTER, _HI_GAVE_AFTER, _TA_GAVE_AFTER, _TE_GAVE_AFTER))
    m = _EN_BEFORE.search(before)
    if m and (not re.search(r"\band\b", m.group("mid")) or re.search(r"\band\s*$", m.group("mid"))):
        gave = bool(_EN_GAVE_AFTER.search(after))
        phrase = before[m.start():] + name
    else:
        m = _EN_DIRECT.search(before) or _HI_WITHOUT.search(before)
        phrase = before[m.start():] + name if m else ""
        gave = gave and not m  # "no painkiller was given"
    if not phrase:
        # "we gave oxygen we did not give aspirin": the second half is not about the oxygen
        m = None if first else next((x for x in (p.search(after) for p in (_EN_AFTER, _HI_AFTER, _TA_AFTER, _TE_AFTER)) if x and _about_this(x, after, name)), None)
        sorry = _SORRY.search(after)
        if not m and sorry:
            rest = after[sorry.end():]
            m = _AFTER_SORRY.search(rest)
            if m and _about_this(m, rest, name):
                return False, True, (name + after[:sorry.end() + m.end()]).strip()
            m = None
        phrase = name + after[:m.end()] if m else ""
    later = _LATER_GIVEN.search((after + following)[:90]) if phrase else None
    if later and not any(re.search(said, later.group(0), re.I) for _, said in TREATMENTS.values()):
        gave = True
    return gave, bool(phrase), re.sub(r"\s+", " ", phrase).strip()


def _state(said: str, text: str) -> tuple[Optional[str], str]:
    """"no" = not given, "both" = given and not given were both said, "yes" = mentioned with nothing against it, None = not mentioned."""
    found = [_read(*m) for m in _mentions(said, text)]
    words = next((p for _, no, p in found if no), "")
    if not words:
        return ("yes" if found else None), ""
    return ("both" if any(gave for gave, _, _ in found) else "no"), words


def _said_for(item: str) -> list[str]:
    known = [said for written, said in TREATMENTS.values() if re.search(written, item, re.I)]
    if known:
        return known
    skip = "given with line tablet tablets injection dose unknown medication medicine medicines"
    return [rf"\b{re.escape(w)}\b" for w in re.findall(r"[a-z]{4,}", item.lower()) if w not in skip.split()][:1]


def not_given(text: str) -> dict[str, str]:
    """Every known treatment that was said to be not given -> the words used."""
    out = {}
    for name, (_, said) in TREATMENTS.items():
        state, words = _state(said, text)
        if state == "no":
            out[name] = words
    return out


def said_not_given(words: Iterable[str], text: str) -> bool:
    """True when one of `words` was said to be not given, and never said to be given."""
    return _state(r"(?<!\w)(?:" + "|".join(map(re.escape, words)) + r")(?!\w)", text)[0] == "no"


def check_not_given(r: FieldResult, texts: list[str]) -> tuple[FieldResult, list[str]]:
    """Takes treatments that were not given out of the list. `texts`: one listen, or both listens of one recording.
    Returns the field and notes for the paramedic. Nothing is dropped without saying so."""
    listed = [str(x) for x in (r.value or [])]
    offered = [x for x in r.alternatives]
    denied = {name: words for text in texts for name, words in not_given(text).items()
              if all(_state(TREATMENTS[name][1], t)[0] in ("no", None) for t in texts)}
    kept, options, why = [], [], []
    for item in [*listed, *offered]:
        states = [max((_state(said, t) for said in _said_for(str(item))), key=lambda s: (None, "yes", "both", "no").index(s[0]), default=(None, "")) for t in texts]
        against = next((words for _, words in states if words), None)
        if against is None:
            (kept if item in listed else options).append(item)
            continue
        if any(state in ("both", "yes") for state, _ in states):  # "yes": one listen heard it given, the other not
            options.append(item)
            why.append(f'Heard "{against}", but also that it was given: {item}. Please listen and decide.')
        else:
            why.append(f'Heard "{against}", so {item} is not listed as given. Please check.')
    notes = [f'Heard "{words}": {name} was NOT given.' for name, words in denied.items()]
    if why:
        rest = r.reason if options and r.reason and any(o in options for o in offered) else None
        return FieldResult(value=[x for x in (r.value or []) if str(x) in kept] or None, status=FieldStatus.UNCERTAIN, alternatives=options,
                           alternatives_heard=r.alternatives_heard, corrected_from=r.corrected_from, reason=" ".join([*why, *([rest] if rest else [])])), notes
    unnamed = [re.sub(r"\s+", " ", m.group(0)).strip() for t in texts for m in _ANY.finditer(t)
               if not any(re.search(said, m.group(0), re.I) for _, said in TREATMENTS.values())]
    if unnamed and not denied:
        # "ஸ்பின் குடுக்கல": something was not given, but its name was misheard
        reason = f'Heard "{unnamed[0]}": something was NOT given. Please check the treatments.'
        if r.status in (FieldStatus.EXTRACTED, FieldStatus.MISSING):
            return FieldResult(value=r.value, status=FieldStatus.UNCERTAIN, alternatives=r.alternatives, reason=reason), notes
        notes.append(reason)
    return r, notes
