#!/usr/bin/env bash
# Set up and check the local AI parts on this Mac. Safe to run again: finished steps are skipped.
#
#   bash ~/Desktop/Voice-AI-v2/backend/scripts/setup_local_ai.sh
#
# Downloads once, about 3 GB in total: Whisper Small, Llama 3.2 3B and one English Piper voice.
# The full output is saved in backend/tests/audio_tests/results/setup_log.txt.
set -u
cd "$(dirname "$0")/.." || exit 1
LOG="tests/audio_tests/results/setup_log.txt"
mkdir -p "$(dirname "$LOG")"
exec > >(tee "$LOG") 2>&1

SUMMARY=""
note() { SUMMARY="${SUMMARY}  $1: $2"$'\n'; }
step() { printf '\n== %s\n' "$1"; }
finish() { printf '\n== Summary\n%s\nSaved in backend/%s\n' "$SUMMARY" "$LOG"; sleep 1; exit "$1"; }

step "1/6 Python packages"
if [ ! -x .venv/bin/python ]; then
  PY=""
  for candidate in python3.12 python3.13 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then PY="$candidate"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ and run this again."
    note "Python" "MISSING"; finish 1
  fi
  echo "Using $("$PY" --version)"
  "$PY" -m venv .venv || { note "Python" "FAILED"; finish 1; }
fi
PYTHON=".venv/bin/python"
if "$PYTHON" -m pip install -q -r requirements.txt -r requirements-local.txt; then note "Python packages" "ok"
else note "Python packages" "FAILED"; finish 1; fi

step "2/6 Project tests"
if "$PYTHON" -m pytest -q; then note "Project tests" "ok"; else note "Project tests" "FAILED"; fi

step "3/6 Speech output (Piper)"
if "$PYTHON" scripts/get_voice.py && "$PYTHON" scripts/check_tts.py; then note "Piper" "ok"; else note "Piper" "FAILED"; fi

step "4/6 Ollama and the language model"
MODEL="$("$PYTHON" -c 'from app.config import get_settings; print(get_settings().local_llm_model)')"
OLLAMA="$(command -v ollama || true)"
[ -z "$OLLAMA" ] && [ -x /Applications/Ollama.app/Contents/Resources/ollama ] && OLLAMA=/Applications/Ollama.app/Contents/Resources/ollama
running() { curl -s --noproxy '*' -m 2 http://127.0.0.1:11434/api/tags >/dev/null; }
LLM_READY=no
if [ -z "$OLLAMA" ]; then
  echo "Ollama is not installed. Get it from https://ollama.com/download, open it once, then run this again."
  note "Ollama" "NOT INSTALLED"
else
  if ! running; then
    if [ -d /Applications/Ollama.app ]; then open -a Ollama; else nohup "$OLLAMA" serve >/dev/null 2>&1 & fi
    for _ in $(seq 1 30); do running && break; sleep 1; done
  fi
  running && echo "Getting $MODEL. The first time is about 2 GB with no progress shown, so please wait."
  if running && "$OLLAMA" pull "$MODEL" 2>/dev/null; then LLM_READY=yes; note "Ollama + $MODEL" "ok"
  else echo "Could not start Ollama or download $MODEL."; note "Ollama + $MODEL" "FAILED"; fi
fi

step "5/6 Extraction: 12 transcripts through $MODEL"
if [ "$LLM_READY" = yes ]; then
  if "$PYTHON" scripts/check_llm.py; then note "Extraction check" "finished"; else note "Extraction check" "FAILED"; fi
else echo "Skipped: Ollama is not ready."; note "Extraction check" "skipped"; fi

step "6/6 Speech recognition: your recordings (several minutes)"
if "$PYTHON" scripts/check_asr.py; then note "Speech recognition" "finished"; else note "Speech recognition" "FAILED"; fi

finish 0
