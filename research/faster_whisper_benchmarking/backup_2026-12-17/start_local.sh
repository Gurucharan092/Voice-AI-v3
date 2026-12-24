#!/usr/bin/env bash
# Start GoldenHour on this Mac. Press Ctrl+C to stop.
#
#   bash ~/Desktop/Voice-AI-v2/start_local.sh                local AI only, no cloud
#   bash ~/Desktop/Voice-AI-v2/start_local.sh --cloud-first  cloud keys from backend/.env, local AI if they fail
#   bash ~/Desktop/Voice-AI-v2/start_local.sh --broken-keys  test: wrong cloud keys, so local AI must take over
set -u
MODE="${1:-}"
case "$MODE" in ""|--cloud-first|--broken-keys) ;; *) echo "Unknown option: $MODE"; exit 1 ;; esac
cd "$(dirname "$0")" || exit 1
[ -x backend/.venv/bin/python ] || { echo "Run this first: bash backend/scripts/setup_local_ai.sh"; exit 1; }
command -v npm >/dev/null || { echo "Node.js is needed for the screens. Install it from https://nodejs.org and run this again."; exit 1; }
for port in 8006 5173; do
  if curl -s --noproxy '*' -m 1 "http://127.0.0.1:$port" >/dev/null; then echo "Port $port is already in use. Is GoldenHour already running?"; exit 1; fi
done

if ! curl -s --noproxy '*' -m 2 http://127.0.0.1:11434/api/tags >/dev/null; then
  if [ -d /Applications/Ollama.app ]; then echo "Starting Ollama"; open -a Ollama; else echo "Ollama is not running: only numbers will be filled in."; fi
fi
if [ ! -d frontend/node_modules ]; then echo "Installing the screens (first time only)"; (cd frontend && npm ci --no-audit --no-fund) || exit 1; fi

PIDS=""
stop() { trap - EXIT INT TERM; kill $PIDS 2>/dev/null; wait 2>/dev/null; echo "Stopped."; }
trap stop EXIT
trap 'exit 0' INT TERM
# Environment values win over backend/.env
export LOCAL_PIPELINE_FALLBACK=true
case "$MODE" in
  --cloud-first) ;;
  --broken-keys) export GROQ_API_KEY="gsk_wrong_on_purpose" GEMINI_API_KEY="wrong-on-purpose" ;;
  *) export GROQ_API_KEY="" GEMINI_API_KEY="" VITE_LOCAL_ONLY=1 ;;  # nothing may call Groq or Gemini
esac
(cd backend && exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8006 --log-level warning) & PIDS="$!"
(cd frontend && exec node_modules/.bin/vite --host 127.0.0.1 --port 5173 --strictPort --logLevel warn) & PIDS="$PIDS $!"

for _ in $(seq 1 60); do
  if curl -s --noproxy '*' -m 1 http://127.0.0.1:8006/health >/dev/null && curl -s --noproxy '*' -m 1 http://127.0.0.1:5173 >/dev/null; then
    printf '\nGoldenHour is running: http://127.0.0.1:5173\n  1. Click Open EMT to record or choose a recording.\n  2. Open the same address in a second tab and click Open ER for the hospital board.\nPress Ctrl+C here to stop.\n'
    command -v open >/dev/null && open http://127.0.0.1:5173
    wait; exit 0
  fi
  sleep 1
done
echo "GoldenHour did not start. The messages above say why."; exit 1
