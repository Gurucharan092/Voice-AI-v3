# Continue on a Windows laptop

Install first: Git, Python 3.12, Node.js 24, and Android Studio (for the phone app). Run the commands in PowerShell.

## 1. Get the project

```powershell
git clone https://github.com/Gurucharan092/Voice-AI-v3.git
cd Voice-AI-v3
python restore_models.py
```

The last command rebuilds the 8 large model files (2.7 GB) from `model_parts/` and checks each one. Keep about 10 GB free.

## 2. Backend and dashboards

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-local.txt
copy ..\.env.example .env
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8006
```

Put your own Groq and Gemini keys in `backend\.env` (keys are never stored in this repository).

In a second window:

```powershell
cd frontend
npm install
npm run dev
```

`start_local.sh` and `backend/scripts/setup_local_ai.sh` were written for the Mac; on Windows use the commands above.
Where a script's notes say `backend/.venv/bin/python`, use `backend\.venv\Scripts\python`.

## 3. Android app

```powershell
cd research\independent_voice_agent\app
npm install
python make_www.py
npx cap sync android
```

Then in Android Studio: Open > `research\independent_voice_agent\app\android`, wait for Gradle, plug in the phone, press Run.
Android Studio writes its own `local.properties` with the Windows SDK path.

## 4. Training the picker (only when needed)

```powershell
cd research\independent_voice_agent
python -m venv train_venv
train_venv\Scripts\python -m pip install -r requirements-train.txt
train_venv\Scripts\python round2\train.py --test-only
```

`test_set/score.py` has the Mac's path to Node (`/usr/local/bin/node`); change it to `node` on Windows.

## Not in this repository

- API keys (`.env` files)
- Local test database and its voice clips (`backend/*.db`, `backend/data/`): the backend makes new ones
- Things that are rebuilt: `node_modules`, Python environments, Android build output, `app/www`
