# GoldenHour offline app (Android first, then iOS)

The tested phone page (`../phone_test/site`) as a real app, built with Capacitor 9. Everything runs on the phone:
the four speech models (Tamil, Hindi, Telugu: AI4Bharat IndicConformer; English: NVIDIA Parakeet, CC-BY-4.0),
the checks (Python in Pyodide), the spoken questions and the read-back. Nothing is sent anywhere unless the tester presses Send.

- The page knows when it runs in the app (`window.Capacitor`): the phone's voice comes from the text-to-speech plugin,
  and results go to the Mac over plain http on the Wi-Fi (`serve.py` prints the address to type in the app).
- `python3 make_www.py` copies the page and the models into `www/` and into the Android app (only what changed).
- The Android project was made with `npx cap add android` (Node 24) and then given: microphone permission, the
  text-to-speech query, and uncompressed model files (`android/app/build.gradle`). Test builds allow plain http for results.

**Run on an Android phone:** Android Studio > Open > `app/android`, wait for Gradle, plug in the phone (USB debugging on), press Run.
