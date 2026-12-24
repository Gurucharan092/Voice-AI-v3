# Track 1: Faster-Whisper research, preserved on 17 December 2026

`backup_2026-12-17/` is a copy of the project as it was that day: 363 files, 117.8 MB. Every copy was compared with its
original by SHA-256: no differences, and no original changed while copying.

| File | What it is |
|---|---|
| `MANIFEST_sha256.csv` | Every file with its size and checksum |
| `uncommitted_changes.patch` | Changes to tracked files that are not in a Git commit |
| `git_state.txt` | Commit, branch and file status at that moment |

Included: application code, scripts, tests, recordings (tests and those made in the app), reference transcript, results,
logs, database, the Piper voice, settings templates and documents.

Not included, because they can be rebuilt or downloaded again: `node_modules`, `.venv`, build output, `__pycache__`, `.git`.
**The Whisper and Llama model files are also not included.** They are outside the project folder on the Mac (Hugging Face
and Ollama storage). Models used: `small`, `large-v3-turbo`, `itsskofficial/livewhisper-ta-medium`,
`Hub84/faster-whisper-hinglish-prime` and Ollama `llama3.2:3b`.

Check the copy again, from this folder:

    python3 -c "import csv,hashlib;b=[r['file'] for r in csv.DictReader(open('MANIFEST_sha256.csv')) if hashlib.sha256(open('backup_2026-12-17/'+r['file'],'rb').read()).hexdigest()!=r['sha256']];print('different:',b or 'none')"

Measured results: `backup_2026-12-17/docs/LOCAL_AI.md`.
