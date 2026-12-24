# Raw Whisper transcripts (unverified)

Machine output, uncorrected; only one runaway repetition is shortened and marked. This is NOT the reference transcript.

Run in Claude's workspace with Whisper large-v3-turbo and large-v3 (sherpa-onnx int8 builds), without GoldenHour's vocabulary prompt. This is not the project's Faster-Whisper setup, so do not count it as a test result.


## GH_TEST_001: English

| Time | turbo | large-v3 |
|---|---|---|
| 0:00-0:07 | Hello emergency, this is the ambulance crew with a pre-arrival handover. We are bringing in a | Hello Emergency, this is the ambulance clean with a pre-arrival handover. We are bringing in a |
| 0:08-0:16 | 57 year old man with severe chest pain. It started about 40 minutes ago. While he was climbing the stairs at home, the pain | 57 year old man with severe chest pain. It started about 40 minutes ago while he was climbing the stairs at home. The pain |
| 0:16-0:24 | spreading to his left arm and jaw. He is sweating a lot. He is a non-diabetic with no drug allergies. | He is spreading to his left arm and jaw. He is sweating a lot. He is a non-diabetic with no known drug allergies. |
| 0:24-0:33 | He is alert and talking to us. Blood pressure is 146/84. Pulse is 106. Respiratory rate is 22. | He is alert and talking to us. Blood pressure is 146 or 84. Pulse is 106. Respiratory rate is 22. |
| 0:33-0:41 | SpO2 is 93% on room hair Blood glucose is 186 ECG is showing | SpO2 is 93% on room hair. Blood glucose is 186. ECG is showing |
| 0:42-0:50 | ST elevation we are given him a 300 milligrams of aspirin put in an IV line | ST elevation we are giving him a 300 milligrams of aspirin put in an IV line |
| 0:52-0:54 | We should reach you in about 9 minutes. | We should reach you in about 9 minutes. |

## GH_TEST_002: Hindi

| Time | turbo | large-v3 |
|---|---|---|
| 0:01-0:09 | पेशेंट एक मैला है, उमर पच्चास साल, सास लेने में बहुत तक्लीफ है, यह चारिस, | पेशंट एक महिला है, उमर 50 साल, सास लेने में बहुत तकलीफ है, ये 40, |
| 0:10-0:18 | मिनिट पहले शुरू हुआ, इनको आस्मा है, किसी दवाई से अलदी नहीं है, पेशन्ट होश में है, | इनको आसमा है, किसी दवाई से अलजी नहीं है, पेशंट खोश में है, |
| 0:19-0:25 | DP 140 by 80 है, Pulse 105 | डीपी 140/82 है पल्स 105 |
| 0:26-0:29 | सास ने सास की गटी अच्वीज | शास की गटी 25 |
| 0:35-0:43 | शुगर 150 नेबुलाइजर दे दिया है ऑक्सिजन लगाया है ऑक्सिजन पर SPO2 | शुगर 150 नेबुलाइजर दे दिया है ओक्सिजन लगाया है ओक्सिजन पर SPO2 |
| 0:44-0:52 | बनावे परसंट तेरा मिनिट में पहुंच जाएंगे | बनावे परसेंट 13 मिनिट में पहुंच जाएंगे |

## GH_TEST_005: Tamil-English

| Time | turbo | turbo, second listen |
|---|---|---|
| 0:00-0:09 | Hello Emergency, ambulanceல் இருந்து பேசரம் ஒரு patient handover குடுக்குனோ, 43 vice female patient |  |
| 0:12-0:18 | कूटित वरों अवंगा डायबेटिक इंसलेंट पोट्टितों साप्ड़ा में इरकांगा |  |
| 0:19-0:27 | சாப்டாமே இருந்தாங்க ஒரு முப்பத்திருந்து நிமிஷ்மா முமாடி | (19.5-36 s) சாப்டாமே இருந்தாங்க ஒரு 32 நிமிஷமா முமாடி ... |
| 0:28-0:35 | அரும்போ setting ஆய் எருந்துச்சே மாய்கமா வந்து |  |
| 0:36-0:43 | அப்பான்தான் அவங்கள் குத்துது... [model got stuck repeating] | அக்காந்தான் அவன்கள் குப்பத்து பென்சிலின் அலர்ஜியிருக்கு பெனிசிலின் அலர்ஜியிருக்கு |
| 0:43-0:48 | இப்போ கொஞ்ச கன்பியுஸ்டா இருக்காங்க அனா பேசராங்க BP 104倍 | (46-53.5 s) BP 104B 96 |
| 0:52-1:00 | 19, pulse 92, respiratory rate 10, spO2 | (53-62 s) பல்ச் 92, ரேஸ்பிரேட்டிரிரேட்ட பத்தம் போது, ஏஸ்பிோடு 99 |
| 1:01-1:06 | 99% , room air , room air , room air , room air , love , | (58-67 s) பார்த்தம் போது SpO2 94% ருமாயர் ருமாயர்லா |
| 1:07-1:15 | பிலட் ஗லுகோஸ் நாப்பத்தியாருதான் இருந்திச்சு, IVலைன் போட்டு, டெக்ஸ்டரோஸ் குடுத்துடோம் |  |
| 1:16-1:20 | இன்னும் பதினாரு நிம்ஷத்தில் ஓஸ்பிட்டல்கு வந்துருவோம் |  |

large-v3 did not finish on the Tamil-English recording. An earlier turbo pass with longer pieces heard "22" instead of "32" minutes, "192" for the end of the BP, and pulse "32".