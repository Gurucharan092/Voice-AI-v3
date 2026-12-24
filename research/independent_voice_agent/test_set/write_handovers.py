"""Writes the made-up handovers of the test set, with every right answer (test_set/written_keys.json and written_scripts.json).
Each handover mixes numbers said in the local language (written as digits, so the voice says them in that language) and in English
(written as English words, as paramedics often say them). Cases, history said and said NOT present, allergies, consciousness,
treatments given and not given all vary. The Tamil, Hindi and Telugu wording is Claude's, to be checked by native speakers.
Only for testing: never used to train anything.   python research/independent_voice_agent/test_set/write_handovers.py"""
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
EN_UNITS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def english(n, style):
    """How a paramedic says a number in English: 142 -> "one forty two" or "one hundred and forty two"."""
    if n < 20:
        return EN_UNITS[n]
    if n < 100:
        return EN_TENS[n // 10] + ("" if n % 10 == 0 else " " + EN_UNITS[n % 10])
    h, r = divmod(n, 100)
    if style == "short" and r >= 10:
        return f"{EN_UNITS[h]} {english(r, style)}"
    return f"{EN_UNITS[h]} hundred" + ("" if r == 0 else f" and {english(r, style)}")


L = {
    "ta": {
        "voices": ["ta-IN-PallaviNeural", "ta-IN-ValluvarNeural"],
        "intro": ["வணக்கம் ஹாஸ்பிட்டல், ஆம்புலன்ஸ்ல இருந்து பேசுறோம்.", "ஹலோ எமர்ஜென்சி, நாங்க ஆம்புலன்ஸ் டீம்."],
        "patient": "{age} வயசு {sex} பேஷண்ட்டை கூட்டிட்டு வரோம்.", "sex": {"male": "ஆண்", "female": "பெண்"},
        "onset": "{n} நிமிஷம் முன்னாடி {what}.",
        "cases": {
            "chest": "நெஞ்சு வலி வந்துச்சு, ரொம்ப வேர்க்குது", "breath": "மூச்சு விட ரொம்ப கஷ்டமா இருக்கு, இருமலும் இருக்கு",
            "fall": "மாடியில இருந்து விழுந்துட்டாங்க, கால் எலும்பு முறிஞ்சிருக்கு", "road": "பைக் ஆக்சிடென்ட் ஆச்சு, தலையில ரத்தம் வருது",
            "stroke": "ஒரு பக்கம் கை கால் தளர்ந்து போச்சு, பேச்சு குழறுது", "seizure": "வலிப்பு வந்துச்சு",
            "abdomen": "வயிறு வலி, வாந்தி எடுக்குறாங்க", "overdose": "தூக்க மாத்திரை நிறைய சாப்பிட்டுட்டாங்க",
            "burns": "கையில சுடு எண்ணெய் பட்டு காயம் ஆயிடுச்சு", "faint": "திடீர்னு மயக்கம் போட்டு விழுந்துட்டாங்க"},
        "history": {"Diabetes": "சுகர்", "High BP": "பிபி", "Asthma": "ஆஸ்துமா", "Heart disease": "ஹார்ட் ப்ராப்ளம்", "Previous stroke": "ஸ்ட்ரோக்",
                    "Kidney disease": "கிட்னி ப்ராப்ளம்", "Thyroid": "தைராய்டு", "Epilepsy": "வலிப்பு நோய்"},
        "has": "{x} இருக்கு.", "has_not": "{x} எதுவும் இல்லை.", "none": "முன்னாடி எந்த நோயும் இல்லை.",
        "allergy": {"None known": "எந்த அலர்ஜியும் இல்லை.", "Penicillin": "பெனிசிலின் அலர்ஜி இருக்கு.", "Sulfa": "சல்பா மருந்து அலர்ஜி இருக்கு."},
        "awake": {"Alert and talking": "சுயநினைவோட நல்லா பேசுறாங்க.", "Confused": "கொஞ்சம் குழப்பமா பேசுறாங்க.",
                  "Drowsy, wakes to voice": "கூப்பிட்டா தான் கண் திறக்கிறாங்க.", "Wakes only to a pinch": "கிள்ளினா மட்டும் தான் அசையுறாங்க.",
                  "No response at all": "எந்த ரெஸ்பான்ஸும் இல்லை, மயக்கத்துல இருக்காங்க."},
        "bp": "பிபி {s} பை {d}.", "pulse": "பல்ஸ் {n}.", "spo2": "எஸ்பிஓ டூ {n} பர்சென்ட்.", "sugar": "சுகர் {n}.",
        "treat": {"Oxygen": "ஆக்சிஜன்", "Aspirin": "ஆஸ்பிரின்", "IV line": "ஐவி லைன்", "IV fluids": "சலைன்", "Nebuliser": "நெபுலைசர்",
                  "Painkiller (tablet or injection)": "வலி ஊசி", "Bandage": "பேண்டேஜ்", "Splint": "ஸ்ப்ளின்ட்", "Neck collar": "நெக் காலர்",
                  "Glucose or dextrose": "குளுக்கோஸ்"},
        "gave": "{x} கொடுத்திருக்கோம்.", "join": ", ", "not_gave": "{x} இன்னும் கொடுக்கல.", "eta": "இன்னும் {n} நிமிஷத்துல ஹாஸ்பிட்டல் வந்துருவோம்."},
    "hi": {
        "voices": ["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"],
        "intro": ["नमस्ते हॉस्पिटल, एम्बुलेंस से बोल रहे हैं।", "हैलो इमरजेंसी, हम एम्बुलेंस टीम से हैं।"],
        "patient": "हम एक {age} साल {sex} को ला रहे हैं।", "sex": {"male": "के पुरुष", "female": "की महिला"},
        "onset": "{n} मिनट पहले {what}।",
        "cases": {
            "chest": "सीने में तेज़ दर्द शुरू हुआ और बहुत पसीना आ रहा है", "breath": "साँस लेने में बहुत तकलीफ़ है और खाँसी भी है",
            "fall": "छत से गिर गए, पैर की हड्डी टूट गई है", "road": "बाइक एक्सीडेंट हुआ, सिर से खून बह रहा है",
            "stroke": "एक तरफ़ का हाथ पैर कमज़ोर हो गया और ज़ुबान लड़खड़ा रही है", "seizure": "दौरा पड़ा",
            "abdomen": "पेट में दर्द है और उल्टी हो रही है", "overdose": "नींद की गोलियाँ ज़्यादा खा लीं",
            "burns": "हाथ पर गर्म तेल गिरने से जल गए", "faint": "अचानक बेहोश होकर गिर गए"},
        "history": {"Diabetes": "शुगर", "High BP": "बीपी", "Asthma": "अस्थमा", "Heart disease": "दिल की बीमारी", "Previous stroke": "स्ट्रोक",
                    "Kidney disease": "किडनी की बीमारी", "Thyroid": "थायराइड", "Epilepsy": "मिर्गी"},
        "has": "पहले से {x} है।", "has_not": "{x} नहीं है।", "none": "कोई पुरानी बीमारी नहीं है।",
        "allergy": {"None known": "किसी दवा से एलर्जी नहीं है।", "Penicillin": "पेनिसिलिन से एलर्जी है।", "Sulfa": "सल्फा दवा से एलर्जी है।"},
        "awake": {"Alert and talking": "होश में हैं और ठीक से बात कर रहे हैं।", "Confused": "उलझन में हैं, बात साफ़ नहीं कर पा रहे।",
                  "Drowsy, wakes to voice": "आवाज़ देने पर ही आँख खोलते हैं।", "Wakes only to a pinch": "सिर्फ़ चिकोटी काटने पर हिलते हैं।",
                  "No response at all": "बेहोश हैं, कोई जवाब नहीं दे रहे।"},
        "bp": "बीपी {s} बाय {d}।", "pulse": "पल्स {n}।", "spo2": "एसपीओ टू {n} परसेंट।", "sugar": "शुगर {n}।",
        "treat": {"Oxygen": "ऑक्सीजन", "Aspirin": "एस्पिरिन", "IV line": "आईवी लाइन", "IV fluids": "सलाइन", "Nebuliser": "नेबुलाइज़र",
                  "Painkiller (tablet or injection)": "दर्द का इंजेक्शन", "Bandage": "पट्टी", "Splint": "स्प्लिंट", "Neck collar": "नेक कॉलर",
                  "Glucose or dextrose": "ग्लूकोज़"},
        "gave": "{x} दे दिया है।", "join": " और ", "not_gave": "{x} अभी नहीं दिया है।", "eta": "हम {n} मिनट में पहुँच जाएंगे।"},
    "te": {
        "voices": ["te-IN-ShrutiNeural", "te-IN-MohanNeural"],
        "intro": ["నమస్తే హాస్పిటల్, అంబులెన్స్ నుంచి మాట్లాడుతున్నాం.", "హలో ఎమర్జెన్సీ, మేము అంబులెన్స్ టీమ్."],
        "patient": "మేము ఒక {age} సంవత్సరాల {sex} పేషెంట్‌ని తీసుకొస్తున్నాం.", "sex": {"male": "మగ", "female": "ఆడ"},
        "onset": "{n} నిమిషాల క్రితం {what}.",
        "cases": {
            "chest": "ఛాతీ నొప్పి వచ్చింది, చాలా చెమట పడుతోంది", "breath": "శ్వాస తీసుకోవడం చాలా కష్టంగా ఉంది, దగ్గు కూడా ఉంది",
            "fall": "మేడ మీద నుంచి పడిపోయారు, కాలు ఎముక విరిగింది", "road": "బైక్ యాక్సిడెంట్ అయింది, తల నుంచి రక్తం వస్తోంది",
            "stroke": "ఒక వైపు చేయి కాలు బలహీనంగా అయింది, మాట తడబడుతోంది", "seizure": "ఫిట్స్ వచ్చాయి",
            "abdomen": "కడుపు నొప్పి ఉంది, వాంతులు అవుతున్నాయి", "overdose": "నిద్ర మాత్రలు ఎక్కువగా వేసుకున్నారు",
            "burns": "చేతి మీద వేడి నూనె పడి కాలిపోయింది", "faint": "అకస్మాత్తుగా స్పృహ తప్పి పడిపోయారు"},
        "history": {"Diabetes": "షుగర్", "High BP": "బీపీ", "Asthma": "ఆస్తమా", "Heart disease": "గుండె జబ్బు", "Previous stroke": "స్ట్రోక్",
                    "Kidney disease": "కిడ్నీ సమస్య", "Thyroid": "థైరాయిడ్", "Epilepsy": "మూర్ఛ వ్యాధి"},
        "has": "{x} ఉంది.", "has_not": "{x} ఏమీ లేదు.", "none": "ఇంతకు ముందు ఏ జబ్బు లేదు.",
        "allergy": {"None known": "ఏ అలర్జీ లేదు.", "Penicillin": "పెనిసిలిన్ అలర్జీ ఉంది.", "Sulfa": "సల్ఫా మందు అలర్జీ ఉంది."},
        "awake": {"Alert and talking": "స్పృహలో ఉన్నారు, బాగా మాట్లాడుతున్నారు.", "Confused": "గందరగోళంగా మాట్లాడుతున్నారు.",
                  "Drowsy, wakes to voice": "పిలిస్తే కళ్లు తెరుస్తున్నారు.", "Wakes only to a pinch": "గిల్లితే మాత్రమే కదులుతున్నారు.",
                  "No response at all": "స్పృహ లేదు, ఏ స్పందన లేదు."},
        "bp": "బీపీ {s} బై {d}.", "pulse": "పల్స్ {n}.", "spo2": "ఎస్పీఓ టూ {n} పర్సెంట్.", "sugar": "షుగర్ {n}.",
        "treat": {"Oxygen": "ఆక్సిజన్", "Aspirin": "ఆస్పిరిన్", "IV line": "ఐవీ లైన్", "IV fluids": "సెలైన్", "Nebuliser": "నెబ్యులైజర్",
                  "Painkiller (tablet or injection)": "నొప్పి ఇంజెక్షన్", "Bandage": "బ్యాండేజ్", "Splint": "స్ప్లింట్", "Neck collar": "నెక్ కాలర్",
                  "Glucose or dextrose": "గ్లూకోజ్"},
        "gave": "{x} ఇచ్చాం.", "join": ", ", "not_gave": "{x} ఇంకా ఇవ్వలేదు.", "eta": "ఇంకా {n} నిమిషాల్లో హాస్పిటల్ చేరుకుంటాం."},
    "en": {
        "voices": ["en-IN-NeerjaNeural", "en-IN-PrabhatNeural"],
        "intro": ["Hello hospital, calling from the ambulance.", "Hello emergency, this is the ambulance crew."],
        "patient": "We are bringing a {age} year old {sex} patient.", "sex": {"male": "male", "female": "female"},
        "onset": "{n} minutes ago {what}.",
        "cases": {
            "chest": "he developed severe chest pain and is sweating a lot", "breath": "the patient has severe difficulty in breathing and a cough",
            "fall": "the patient fell from the terrace and has a broken bone in the leg", "road": "there was a bike accident and the head is bleeding",
            "stroke": "there is weakness on one side and slurred speech", "seizure": "the patient had a seizure",
            "abdomen": "there is abdominal pain and vomiting", "overdose": "the patient took too many sleeping pills",
            "burns": "hot oil fell on the hand causing burns", "faint": "the patient suddenly fainted and collapsed"},
        "history": {"Diabetes": "diabetes", "High BP": "high blood pressure", "Asthma": "asthma", "Heart disease": "heart disease", "Previous stroke": "stroke",
                    "Kidney disease": "kidney disease", "Thyroid": "thyroid problem", "Epilepsy": "epilepsy"},
        "has": "There is a history of {x}.", "has_not": "No history of {x}.", "none": "No previous medical history.",
        "allergy": {"None known": "No known drug allergies.", "Penicillin": "Allergic to penicillin.", "Sulfa": "Allergic to sulfa drugs."},
        "awake": {"Alert and talking": "The patient is alert and talking.", "Confused": "The patient is confused.",
                  "Drowsy, wakes to voice": "The patient is drowsy and opens eyes only when called.", "Wakes only to a pinch": "The patient responds only to a pinch.",
                  "No response at all": "The patient is unresponsive."},
        "bp": "BP {s} by {d}.", "pulse": "Pulse {n}.", "spo2": "SpO2 {n} percent.", "sugar": "Sugar {n}.",
        "treat": {"Oxygen": "oxygen", "Aspirin": "aspirin", "IV line": "an IV line", "IV fluids": "IV fluids", "Nebuliser": "a nebuliser",
                  "Painkiller (tablet or injection)": "a painkiller injection", "Bandage": "a bandage", "Splint": "a splint", "Neck collar": "a neck collar",
                  "Glucose or dextrose": "glucose"},
        "gave": "We have given {x}.", "join": " and ", "not_gave": "{x} not given yet.", "eta": "We will reach in {n} minutes."},
}
CASES = {  # case -> (main problem, symptoms, treatments that fit)
    "chest": ("Chest pain", ["Chest pain", "Sweating"], ["Oxygen", "Aspirin", "IV line"]),
    "breath": ("Breathing difficulty", ["Breathing difficulty", "Cough"], ["Oxygen", "Nebuliser"]),
    "fall": ("Fall", ["Broken bone"], ["Splint", "Painkiller (tablet or injection)"]),
    "road": ("Road accident", ["Bleeding"], ["Bandage", "Neck collar", "IV line"]),
    "stroke": ("Stroke signs", ["Weakness on one side", "Slurred speech"], ["Oxygen", "IV line"]),
    "seizure": ("Seizure", ["Seizure"], ["Oxygen", "IV line"]),
    "abdomen": ("Abdominal pain", ["Abdominal pain", "Vomiting"], ["IV fluids", "Painkiller (tablet or injection)"]),
    "overdose": ("Poisoning or overdose", [], ["Oxygen", "IV fluids"]),
    "burns": ("Burns", [], ["Bandage", "Painkiller (tablet or injection)", "IV fluids"]),
    "faint": ("Unconscious or fainted", ["Dizzy or fainting"], ["Glucose or dextrose", "IV line"]),
}


def one(lang, i, rnd):
    t = L[lang]
    case = list(CASES)[i % len(CASES)]
    chief, symptoms, fits = CASES[case]
    style = rnd.choice(["short", "long"])
    say = lambda n: english(n, style) if rnd.random() < 0.5 else str(n)  # noqa: E731
    age, sex, onset, eta = rnd.randint(18, 85), rnd.choice(["male", "female"]), rnd.choice([10, 15, 20, 25, 30, 40, 45]), rnd.randint(5, 20)
    s, d = rnd.randint(95, 185), 0
    d = rnd.randint(55, min(110, s - 30))
    pulse, spo2, sugar = rnd.randint(55, 145), rnd.randint(86, 100), rnd.randint(75, 340)
    has = rnd.sample(list(t["history"]), rnd.choice([0, 1, 1, 2]))
    has_not = rnd.sample([h for h in t["history"] if h not in has], rnd.choice([0, 0, 1]))
    allergy = rnd.choice(["None known", "None known", "Penicillin", "Sulfa"])
    awake = rnd.choice(list(t["awake"]))
    gave = rnd.sample(fits, rnd.randint(1, len(fits)))
    not_gave = [x for x in fits if x not in gave][:1] if rnd.random() < 0.4 else []
    parts = [rnd.choice(t["intro"]), t["patient"].format(age=say(age), sex=t["sex"][sex]), t["onset"].format(n=say(onset), what=t["cases"][case])]
    parts += [t["has"].format(x=t["history"][h]) for h in has] + [t["has_not"].format(x=t["history"][h]) for h in has_not]
    if not has and not has_not:
        parts.append(t["none"])
    parts += [t["allergy"][allergy], t["awake"][awake]]
    vitals = [t["bp"].format(s=say(s), d=say(d)), t["pulse"].format(n=say(pulse)), t["spo2"].format(n=say(spo2)), t["sugar"].format(n=say(sugar))]
    rnd.shuffle(vitals)
    parts += vitals + [t["gave"].format(x=t["join"].join(t["treat"][x] for x in gave))]
    parts += [t["not_gave"].format(x=t["treat"][x]) for x in not_gave] + [t["eta"].format(n=say(eta))]
    key = {"id": f"W-{lang}-{i + 1:02d}", "language": lang, "voice": t["voices"][i % 2], "case": case, "source": "written by Claude, AI voice",
           "numbers": {"patient.age": age, "symptom_onset": onset, "eta_minutes": eta, "vitals.blood_pressure": f"{s}/{d}", "vitals.pulse": pulse,
                       "vitals.spo2": spo2, "vitals.blood_glucose": sugar},
           "lists": {"chief_complaint": [chief], "symptoms": symptoms, "medical_history": has or ["None known"], "allergies": [allergy],
                     "vitals.consciousness": [awake], "interventions": gave},
           "also": {"symptoms": ["Pain"] if case in ("fall", "burns", "road") else []}, "not_given": not_gave}
    if case == "faint":
        key["also"]["chief_complaint"] = ["Low or high sugar"]
    return key, " ".join(parts)


if __name__ == "__main__":
    rnd, keys, scripts = random.Random(2212), [], {}
    for lang in L:
        for i in range(25):
            k, text = one(lang, i, rnd)
            keys.append(k)
            scripts[k["id"]] = {"voice": k["voice"], "text": text}
    (HERE / "written_keys.json").write_text(json.dumps(keys, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "written_scripts.json").write_text(json.dumps(scripts, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(keys), "handovers written")
    for lang in L:
        print(scripts[f"W-{lang}-03"]["text"])
