"""How each tap-list item may be said, in Tamil, Hindi, Telugu and English, the way the phone's speech models write it
(English medical words in Tamil, Hindi or Telugu letters). Written by Claude for training only: the 25 real test transcripts
were not copied. To be checked by native speakers before training counts."""

# chief complaint / symptom phrases: item -> {lang: [phrases]}
SAID = {
    "Breathing difficulty": {"ta": ["மூச்சு விட ரொம்ப கஷ்டமா இருக்கு", "மூச்சு திணறல் இருக்கு", "ப்ரீதிங் டிஃபிகல்ட்டி இருக்கு"],
                             "hi": ["सांस लेने में बहुत तकलीफ है", "सांस फूल रही है", "ब्रीदिंग में दिक्कत है"],
                             "te": ["ఊపిరి తీసుకోవడం కష్టంగా ఉంది", "శ్వాస ఆడట్లేదు", "బ్రీతింగ్ ప్రాబ్లం ఉంది"],
                             "en": ["short of breath", "difficulty breathing", "struggling to breathe"]},
    "Chest pain": {"ta": ["நெஞ்சு வலி இருக்கு", "நெஞ்சுல ரொம்ப வலிக்குது", "செஸ்ட் பெயின் இருக்கு"],
                   "hi": ["सीने में दर्द है", "छाती में तेज़ दर्द है", "चेस्ट पेन है"],
                   "te": ["ఛాతీ నొప్పి ఉంది", "గుండెల్లో నొప్పిగా ఉంది", "చెస్ట్ పెయిన్ ఉంది"],
                   "en": ["chest pain", "central chest pain", "crushing pain in the chest"]},
    "Abdominal pain": {"ta": ["வயிறு வலி இருக்கு", "வயித்துல ரொம்ப வலிக்குது"], "hi": ["पेट में दर्द है", "पेट में बहुत दर्द हो रहा है"],
                       "te": ["కడుపు నొప్పి ఉంది", "కడుపులో బాగా నొప్పిగా ఉంది"], "en": ["abdominal pain", "severe stomach pain"]},
    "Vomiting": {"ta": ["வாந்தி எடுத்தாங்க", "ரெண்டு தடவை வாமிட் பண்ணாங்க"], "hi": ["उल्टी हुई है", "दो बार उल्टी की"],
                 "te": ["వాంతులు అయ్యాయి", "రెండుసార్లు వాంతి చేసుకున్నాడు"], "en": ["vomited", "vomiting twice"]},
    "Fever": {"ta": ["காய்ச்சல் இருக்கு", "ஹை ஃபீவர் இருக்கு"], "hi": ["बुखार है", "तेज़ बुखार है"], "te": ["జ్వరం ఉంది", "బాగా జ్వరంగా ఉంది"],
              "en": ["fever", "high temperature"]},
    "Stroke signs": {"ta": ["ஒரு பக்கம் கை கால் வராம இருக்கு வாய் கோணிருக்கு", "ஸ்ட்ரோக் மாதிரி இருக்கு"],
                     "hi": ["एक तरफ़ हाथ पैर काम नहीं कर रहे मुंह टेढ़ा है", "स्ट्रोक के लक्षण हैं"],
                     "te": ["ఒక వైపు చేయి కాలు పని చేయట్లేదు మూతి వంకరగా ఉంది", "స్ట్రోక్ లక్షణాలు ఉన్నాయి"],
                     "en": ["suspected stroke", "signs of a stroke"]},
    "Fall": {"ta": ["கீழே விழுந்துட்டாங்க", "மாடியில இருந்து விழுந்துட்டாரு"], "hi": ["नीचे गिर गए", "छत से गिर गए"],
             "te": ["కింద పడ్డాడు", "మెట్ల మీద నుంచి జారి పడ్డాడు"], "en": ["had a fall", "fell from a height"]},
    "Road accident": {"ta": ["பைக் ஆக்சிடென்ட் ஆயிடுச்சு", "ரோடு ஆக்சிடென்ட்"], "hi": ["सड़क दुर्घटना हुई है", "बाइक एक्सीडेंट हुआ है"],
                      "te": ["రోడ్డు ప్రమాదం జరిగింది", "బైక్ యాక్సిడెంట్ అయింది"], "en": ["road traffic accident", "was hit by a lorry"]},
    "Bleeding": {"ta": ["ரத்தம் நிறைய போகுது", "ரொம்ப ப்ளீடிங் ஆகுது"], "hi": ["बहुत खून बह रहा है", "ब्लीडिंग हो रही है"],
                 "te": ["రక్తం బాగా పోతుంది", "బ్లీడింగ్ అవుతుంది"], "en": ["bleeding heavily", "lot of blood loss"]},
    "Unconscious or fainted": {"ta": ["மயங்கி விழுந்துட்டாங்க", "திடீர்னு மயக்கம் போட்டுட்டாங்க"], "hi": ["बेहोश होकर गिर गए", "अचानक बेहोश हो गए"],
                               "te": ["స్పృహ తప్పి పడిపోయాడు", "సడన్‌గా కళ్ళు తిరిగి పడిపోయింది"], "en": ["collapsed", "found unconscious"]},
    "Seizure": {"ta": ["ஃபிட்ஸ் வந்துச்சு", "வலிப்பு வந்துச்சு"], "hi": ["दौरा पड़ा", "झटके आए"], "te": ["ఫిట్స్ వచ్చాయి", "మూర్ఛ వచ్చింది"],
                "en": ["had a seizure", "fitting"]},
    "Low or high sugar": {"ta": ["சுகர் ரொம்ப கம்மியா இருக்கு", "லோ சுகர்"], "hi": ["शुगर बहुत कम हो गई है", "शुगर लो है"],
                          "te": ["షుగర్ బాగా తగ్గింది", "షుగర్ లో అయింది"], "en": ["low blood sugar", "hypoglycaemia"]},
    "Allergic reaction": {"ta": ["தேனீ கொட்டி அலர்ஜி ரியாக்ஷன் ஆயிருக்கு", "அலர்ஜி ரியாக்ஷன்"], "hi": ["मधुमक्खी ने काटा एलर्जी रिएक्शन है", "एलर्जिक रिएक्शन है"],
                          "te": ["తేనెటీగ కుట్టి అలర్జీ రియాక్షన్ వచ్చింది", "అలర్జిక్ రియాక్షన్"], "en": ["allergic reaction", "anaphylaxis after a sting"]},
    "Burns": {"ta": ["தீக்காயம் ஆயிருக்கு", "சுடுதண்ணி கொட்டி காயம்"], "hi": ["जल गए हैं", "गरम पानी से बर्न्स हुए हैं"],
              "te": ["కాలిన గాయాలు ఉన్నాయి", "వేడి నీళ్ళు పడి కాలింది"], "en": ["burns", "scald injury"]},
    "Pregnancy": {"ta": ["பிரக்னென்ட் லேபர் பெயின் வந்திருக்கு", "பிரசவ வலி"], "hi": ["प्रेग्नेंट हैं प्रसव पीड़ा है", "लेबर पेन शुरू हुआ"],
                  "te": ["గర్భిణి నొప్పులు వస్తున్నాయి", "డెలివరీ నొప్పులు"], "en": ["pregnant and in labour", "labour pains"]},
    "Poisoning or overdose": {"ta": ["தூக்க மாத்திரை நிறைய சாப்பிட்டுட்டாங்க", "விஷம் குடிச்சுட்டாங்க"], "hi": ["नींद की गोलियां ज़्यादा खा लीं", "ज़हर पी लिया"],
                              "te": ["నిద్ర మాత్రలు ఎక్కువ వేసుకున్నాడు", "పురుగుల మందు తాగాడు"], "en": ["overdose of tablets", "swallowed poison"]},
    # symptoms only
    "Dizzy or fainting": {"ta": ["தலை சுத்துது", "மயக்கமா இருக்கு"], "hi": ["चक्कर आ रहे हैं", "चक्कर आया"], "te": ["తల తిరుగుతుంది", "కళ్ళు తిరుగుతున్నాయి"],
                          "en": ["dizzy", "feeling faint"]},
    "Sweating": {"ta": ["ரொம்ப வேர்க்குது", "ஸ்வெட்டிங் இருக்கு"], "hi": ["बहुत पसीना आ रहा है", "पसीने से भीगे हैं"], "te": ["చెమటలు పడుతున్నాయి", "బాగా చెమట పోస్తుంది"],
                 "en": ["sweating a lot", "clammy and sweaty"]},
    "Broken bone": {"ta": ["கால் உடைஞ்சிருக்கு", "கை ஃப்ராக்சர் ஆயிருக்கு"], "hi": ["हाथ टूट गया है", "पैर में फ्रैक्चर है"], "te": ["కాలు విరిగింది", "చేయి ఫ్రాక్చర్ అయింది"],
                    "en": ["leg is broken", "fractured arm"]},
    "Swelling": {"ta": ["முகம் வீங்கிருக்கு", "கால் வீக்கம் இருக்கு"], "hi": ["चेहरा सूज गया है", "सूजन है"], "te": ["ముఖం వాచింది", "వాపు ఉంది"],
                 "en": ["face is swollen", "swelling of the lips"]},
    "Weakness on one side": {"ta": ["வலது கை கால் வீக்கா இருக்கு", "இடது பக்கம் பலவீனமா இருக்கு"], "hi": ["दाहिने हाथ पैर में कमज़ोरी है", "बाईं तरफ़ कमज़ोरी है"],
                             "te": ["కుడి చేయి కాలు బలహీనంగా ఉంది", "ఎడమ వైపు వీక్‌గా ఉంది"], "en": ["right-sided weakness", "weak on the left side"]},
    "Slurred speech": {"ta": ["பேச்சு குளறுது", "சரியா பேச முடியல"], "hi": ["बोलने में लड़खड़ाहट है", "आवाज़ साफ़ नहीं आ रही"], "te": ["మాట తడబడుతుంది", "సరిగ్గా మాట్లాడలేకపోతున్నాడు"],
                       "en": ["slurred speech", "speech is slurred"]},
    "Pain": {"ta": ["ரொம்ப வலியா இருக்கு", "வலியில துடிக்கிறாங்க"], "hi": ["बहुत दर्द में हैं", "दर्द हो रहा है"], "te": ["బాగా నొప్పిగా ఉంది", "నొప్పితో బాధపడుతున్నాడు"],
             "en": ["in a lot of pain", "severe pain"]},
    "Headache": {"ta": ["தலை வலி இருக்கு"], "hi": ["सिर में दर्द है"], "te": ["తల నొప్పి ఉంది"], "en": ["headache"]},
}
# The main complaint that also counts as a symptom of the same name
SAME_SYMPTOM = {"Breathing difficulty", "Chest pain", "Abdominal pain", "Vomiting", "Fever", "Bleeding", "Seizure"}
# symptoms that go with each main complaint (a stroke also brings weakness and slurred speech, a fall a broken bone ...)
GOES_WITH = {
    "Breathing difficulty": ["Sweating", "Dizzy or fainting", "Chest pain"], "Chest pain": ["Sweating", "Breathing difficulty", "Vomiting", "Dizzy or fainting"],
    "Abdominal pain": ["Vomiting", "Fever", "Pain"], "Vomiting": ["Abdominal pain", "Fever", "Dizzy or fainting"], "Fever": ["Headache", "Vomiting"],
    "Stroke signs": ["Weakness on one side", "Slurred speech", "Headache"], "Fall": ["Broken bone", "Bleeding", "Pain", "Headache"],
    "Road accident": ["Broken bone", "Bleeding", "Pain"], "Bleeding": ["Dizzy or fainting", "Pain", "Vomiting"], "Unconscious or fainted": ["Sweating", "Vomiting"],
    "Seizure": ["Headache", "Vomiting"], "Low or high sugar": ["Sweating", "Dizzy or fainting"], "Allergic reaction": ["Swelling", "Breathing difficulty"],
    "Burns": ["Pain", "Swelling"], "Pregnancy": ["Pain", "Bleeding", "Abdominal pain"], "Poisoning or overdose": ["Vomiting", "Dizzy or fainting"],
}

HISTORY = {
    "Asthma": {"ta": ["ஆஸ்துமா", "ஆஸ்மா"], "hi": ["अस्थमा", "दमा"], "te": ["ఆస్తమా", "ఉబ్బసం"], "en": ["asthma"]},
    "Diabetes": {"ta": ["சுகர்", "டயபெட்டிஸ்"], "hi": ["डायबिटीज़", "शुगर"], "te": ["డయాబెటీస్", "షుగర్"], "en": ["diabetes"]},
    "High BP": {"ta": ["பிபி", "ஹைப்பர்டென்ஷன்"], "hi": ["बीपी", "हाई ब्लड प्रेशर"], "te": ["బీపీ", "హై బీపీ"], "en": ["high blood pressure", "hypertension"]},
    "Heart disease": {"ta": ["ஹார்ட் ப்ராப்ளம்", "இதய நோய்"], "hi": ["दिल की बीमारी", "हार्ट प्रॉब्लम"], "te": ["గుండె జబ్బు", "హార్ట్ ప్రాబ్లం"], "en": ["heart disease", "angina"]},
    "Previous stroke": {"ta": ["முன்னாடி ஸ்ட்ரோக்"], "hi": ["पहले स्ट्रोक"], "te": ["ఇంతకు ముందు స్ట్రోక్"], "en": ["a previous stroke"]},
    "Epilepsy": {"ta": ["எபிலெப்ஸி", "வலிப்பு நோய்"], "hi": ["मिर्गी", "एपिलेप्सी"], "te": ["ఎపిలెప్సీ", "మూర్ఛ వ్యాధి"], "en": ["epilepsy"]},
    "Kidney disease": {"ta": ["கிட்னி ப்ராப்ளம்"], "hi": ["किडनी की बीमारी"], "te": ["కిడ్నీ సమస్య"], "en": ["kidney disease"]},
    "Thyroid": {"ta": ["தைராய்டு"], "hi": ["थायरॉइड"], "te": ["థైరాయిడ్"], "en": ["thyroid problems"]},
    "Pregnant": {"ta": ["பிரக்னென்ட்"], "hi": ["प्रेग्नेंसी"], "te": ["ప్రెగ్నెన్సీ"], "en": ["pregnancy"]},
}
# "{x}" is a history item. HAS = it is there, NOT = said NOT to be there (the "no diabetes" trap), NONE = no history at all
HAS = {"ta": ["அவங்களுக்கு {x} இருக்கு", "{x} ஹிஸ்டரி இருக்கு"], "hi": ["उन्हें {x} है", "{x} की हिस्ट्री है"], "te": ["అతనికి {x} ఉంది", "{x} హిస్టరీ ఉంది"],
       "en": ["known history of {x}", "has {x}"]}
NOT = {"ta": ["{x} இல்ல", "{x} எதுவும் கிடையாது"], "hi": ["{x} नहीं है", "{x} की कोई हिस्ट्री नहीं"], "te": ["{x} లేదు", "{x} ఏమీ లేదు"], "en": ["not {x}", "no {x}"]}
NONE_HISTORY = {"ta": ["வேற எந்த ப்ராப்ளமும் இல்ல", "முன்னாடி எந்த நோயும் இல்ல"], "hi": ["कोई पुरानी बीमारी नहीं है", "पहले कोई प्रॉब्लम नहीं थी"],
                "te": ["ఇంకే హిస్టరీ లేదు", "ముందు ఏ జబ్బూ లేదు"], "en": ["no past medical history", "previously fit and well"]}

ALLERGY = {"Penicillin": {"ta": ["பெனிசிலின்"], "hi": ["पेनिसिलिन"], "te": ["పెన్సిలిన్"], "en": ["penicillin"]},
           "Sulfa": {"ta": ["சல்ஃபா"], "hi": ["सल्फा"], "te": ["సల్ఫా"], "en": ["sulfa drugs"]},
           "Aspirin": {"ta": ["ஆஸ்பிரின்"], "hi": ["एस्पिरिन"], "te": ["ఆస్పిరిన్"], "en": ["aspirin"]},
           "Painkillers": {"ta": ["பெயின்கில்லர்"], "hi": ["पेनकिलर"], "te": ["పెయిన్ కిల్లర్"], "en": ["painkillers"]}}
ALLERGIC = {"ta": ["{x} அலர்ஜி இருக்கு"], "hi": ["{x} से एलर्जी है"], "te": ["{x} అలర్జీ ఉంది"], "en": ["allergic to {x}"]}
NO_ALLERGY = {"ta": ["எந்த அலர்ஜியும் இல்ல", "அலர்ஜி எதுவும் கிடையாது"], "hi": ["कोई एलर्जी नहीं है", "किसी दवा से एलर्जी नहीं"],
              "te": ["అలర్జీ ఏమీ లేదు", "ఏ మందుకీ అలర్జీ లేదు"], "en": ["no known allergies", "no drug allergies"]}

AWAKE = {
    "Alert and talking": {"ta": ["முழிச்சிட்டு தான் இருக்காங்க பேசுறாங்க", "நல்லா பேசிட்டு இருக்காங்க"], "hi": ["होश में हैं और बात कर रहे हैं", "अलर्ट हैं बात कर रहे हैं"],
                          "te": ["స్పృహలో ఉండి మాట్లాడుతున్నాడు", "అలర్ట్‌గా ఉంది మాట్లాడుతుంది"], "en": ["alert and talking", "fully conscious and talking"]},
    "Confused": {"ta": ["கொஞ்சம் கன்ஃப்யூஸ்டா இருக்காங்க", "குழப்பமா இருக்காங்க"], "hi": ["थोड़े कन्फ्यूज़्ड हैं", "उलझन में हैं"],
                 "te": ["కొంచెం కన్ఫ్యూజ్డ్‌గా ఉన్నాడు", "అయోమయంగా ఉంది"], "en": ["confused", "disoriented"]},
    "Drowsy, wakes to voice": {"ta": ["தூக்க கலக்கமா இருக்காங்க கூப்பிட்டா ரெஸ்பான்ட் பண்றாங்க", "டிரவ்ஸியா இருக்காங்க"],
                               "hi": ["ड्राउज़ी हैं आवाज़ देने पर जवाब देते हैं", "नींद में हैं बुलाने पर आंख खोलते हैं"],
                               "te": ["డ్రౌజీగా ఉన్నాడు పిలిస్తే స్పందిస్తున్నాడు", "మగతగా ఉంది పిలిస్తే కళ్ళు తెరుస్తుంది"], "en": ["drowsy but responds to voice", "drowsy, opens eyes to voice"]},
    "Wakes only to a pinch": {"ta": ["கிள்ளினா தான் ரெஸ்பான்ட் பண்றாங்க"], "hi": ["सिर्फ़ चिकोटी काटने पर हिलते हैं"], "te": ["గిల్లితే మాత్రమే స్పందిస్తున్నాడు"],
                              "en": ["responds only to pain"]},
    "No response at all": {"ta": ["எந்த ரெஸ்பான்ஸும் இல்ல", "சுயநினைவு இல்லாம இருக்காங்க"], "hi": ["बिल्कुल रिस्पॉन्ड नहीं कर रहे", "बेहोश हैं कोई जवाब नहीं"],
                           "te": ["అసలు రెస్పాండ్ అవ్వట్లేదు", "స్పృహ లేదు"], "en": ["unresponsive", "not responding at all"]},
}

TREAT = {
    "Oxygen": {"ta": ["ஆக்சிஜன்", "ஆக்ஸிஜன் மாஸ்க்"], "hi": ["ऑक्सीजन", "ऑक्सीजन मास्क"], "te": ["ఆక్సిజన్", "ఆక్సిజన్ మాస్క్"], "en": ["oxygen", "oxygen by mask"]},
    "Nebuliser": {"ta": ["நெபுலைசர்"], "hi": ["नेबुलाइज़र"], "te": ["నెబులైజర్"], "en": ["a nebuliser", "salbutamol nebs"]},
    "IV line": {"ta": ["ஐவி லைன்", "கேனுலா"], "hi": ["आईवी लाइन", "कैनुला"], "te": ["ఐవి లైన్", "క్యాన్యులా"], "en": ["an IV line", "a cannula"]},
    "IV fluids": {"ta": ["ஐவி ஃப்ளூயிட்ஸ்", "சலைன்"], "hi": ["आईवी फ्लूइड", "सलाइन"], "te": ["ఐవీ ఫ్లూయిడ్స్", "సెలైన్"], "en": ["IV fluids", "normal saline"]},
    "Aspirin": {"ta": ["ஆஸ்பிரின்"], "hi": ["एस्पिरिन"], "te": ["ఆస్పిరిన్"], "en": ["aspirin"]},
    "Glucose or dextrose": {"ta": ["குளுக்கோஸ் ட்ரிப்", "டெக்ஸ்ட்ரோஸ்"], "hi": ["ग्लूकोज़ ड्रिप", "डेक्सट्रोज़"], "te": ["గ్లూకోజ్ డ్రిప్", "డెక్స్ట్రోజ్"],
                            "en": ["dextrose", "IV glucose"]},
    "Painkiller (tablet or injection)": {"ta": ["பெயின்கில்லர்", "வலி ஊசி"], "hi": ["पेनकिलर", "दर्द का इंजेक्शन"], "te": ["పెయిన్ కిల్లర్", "నొప్పి ఇంజెక్షన్"],
                                         "en": ["a painkiller", "morphine"]},
    "Bandage": {"ta": ["பேண்டேஜ்", "கட்டு"], "hi": ["पट्टी", "ड्रेसिंग"], "te": ["బ్యాండేజ్", "డ్రెస్సింగ్"], "en": ["a bandage", "a dressing"]},
    "Splint": {"ta": ["ஸ்ப்ளின்ட்"], "hi": ["स्प्लिंट"], "te": ["స్ప్లింట్"], "en": ["a splint"]},
    "Neck collar": {"ta": ["நெக் காலர்"], "hi": ["नेक कॉलर"], "te": ["నెక్ కాలర్"], "en": ["a neck collar", "a C-collar"]},
    "CPR": {"ta": ["சிபிஆர்"], "hi": ["सीपीआर"], "te": ["సీపీఆర్"], "en": ["CPR"]},
    "Adrenaline": {"ta": ["அட்ரினலின் ஊசி"], "hi": ["एड्रेनालाईन इंजेक्शन"], "te": ["అడ్రినలిన్ ఇంజెక్షన్"], "en": ["adrenaline", "IM adrenaline"]},
}
# Medicines are given; lines, masks, bandages and collars are put on; CPR is done
GAVE = {"ta": ["{x} கொடுத்திருக்கோம்", "{x} கொடுத்தாச்சு"], "hi": ["{x} दिया है", "{x} दे दिया"], "te": ["{x} ఇచ్చాం", "{x} ఇచ్చేశాం"],
        "en": ["we have given {x}", "{x} given"]}
PUT = {"ta": ["{x} போட்டிருக்கோம்", "{x} போட்டாச்சு"], "hi": ["{x} लगाया है", "{x} लगा दिया"], "te": ["{x} వేశాం", "{x} పెట్టాం"],
       "en": ["{x} in place", "we put on {x}"]}
DONE = {"ta": ["{x} பண்ணோம்", "{x} ஸ்டார்ட் பண்ணிருக்கோம்"], "hi": ["{x} किया", "{x} शुरू किया है"], "te": ["{x} చేశాం", "{x} స్టార్ట్ చేశాం"],
        "en": ["{x} started", "we did {x}"]}
PUT_ON = {"Oxygen", "IV line", "IV fluids", "Bandage", "Splint", "Neck collar"}
NOT_GIVEN = {"ta": ["{x} கொடுக்கல", "{x} இன்னும் கொடுக்கல"], "hi": ["{x} नहीं दिया", "{x} अभी नहीं दिया"], "te": ["{x} ఇవ్వలేదు", "{x} ఇంకా ఇవ్వలేదు"],
             "en": ["{x} not given", "we did not give {x}"]}
NOT_PUT = {"ta": ["{x} போடல", "{x} போட ட்ரை பண்ணோம் ஆனா முடியல"], "hi": ["{x} नहीं लगाया", "{x} लगाने की कोशिश की पर नहीं लगा पाए"],
           "te": ["{x} వేయలేదు", "{x} వేయడానికి ప్రయత్నించాం కానీ కుదరలేదు"], "en": ["{x} not put in", "tried {x} but could not get it"]}

INTRO = {"ta": ["ஹலோ எமர்ஜென்சி ஆம்புலன்ஸ்ல இருந்து பேசுறோம்", "வணக்கம் ஹாஸ்பிட்டல்", ""], "hi": ["हैलो इमरजेंसी एम्बुलेंस से बोल रहे हैं", "नमस्ते हॉस्पिटल", ""],
         "te": ["హలో ఎమర్జెన్సీ అంబులెన్స్ నుంచి మాట్లాడుతున్నాం", "నమస్తే హాస్పిటల్", ""], "en": ["Hello emergency, ambulance crew here", "Hi ED", ""]}
PATIENT = {"ta": "{age} வயசு {sex} பேஷண்ட்டை கூட்டிட்டு வரோம்", "hi": "हम एक {age} साल {of} {sex} को ला रहे हैं", "te": "మేము ఒక {age} సంవత్సరాల {sex} పేషెంట్‌ని తీసుకొస్తున్నాం",
           "en": "we are bringing a {age} year old {sex}"}
SEX = {"ta": {"M": "ஆண்", "F": "பெண்"}, "hi": {"M": "पुरुष", "F": "महिला"}, "te": {"M": "మేల్", "F": "ఫీమేల్"}, "en": {"M": "man", "F": "woman"}}
ONSET = {"ta": "{n} நிமிஷம் முன்னாடி", "hi": "{n} मिनट पहले", "te": "{n} నిమిషాల క్రితం", "en": "{n} minutes ago"}
VITALS = {"ta": {"bp": "பிபி {a} பை {b}", "pulse": "பல்ஸ் {a}", "spo2": "எஸ்பிஓ டூ {a} பர்சன்ட்", "sugar": "சுகர் {a}", "sorry": "சாரி"},
          "hi": {"bp": "बीपी {a} बाई {b}", "pulse": "पल्स {a}", "spo2": "एसपीओ टू {a} परसेंट", "sugar": "शुगर {a}", "sorry": "सॉरी"},
          "te": {"bp": "బీపీ {a} బై {b}", "pulse": "పల్స్ {a}", "spo2": "ఎస్పీఓ టు {a} పర్సెంట్", "sugar": "షుగర్ {a}", "sorry": "సారీ"},
          "en": {"bp": "BP {a} over {b}", "pulse": "pulse {a}", "spo2": "sats {a} percent", "sugar": "sugar {a}", "sorry": "sorry"}}
ETA = {"ta": "இன்னும் {n} நிமிஷத்துல வந்துருவோம்", "hi": "हम {n} मिनट में पहुंच जाएंगे", "te": "{n} నిమిషాల్లో రీచ్ అవుతాం", "en": "we will be with you in {n} minutes"}
FILLER = {"ta": ["அப்புறம்", "வந்து", "அது வந்து"], "hi": ["और", "फिर", "वो"], "te": ["ఇంకా", "అంటే", "ఆ"], "en": ["and", "also", "um"]}
