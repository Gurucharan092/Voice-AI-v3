"""Train the list picker: MuRIL reads a handover and ticks tap-list items. It cannot write anything else.
Then tests it on the 25 real transcripts (llm_test/cases_all.json), which it never sees in training.

    cd ~/Desktop/Voice-AI-v2/research/independent_voice_agent
    train_venv/bin/python round2/train.py              (train, then test)
    train_venv/bin/python round2/train.py --test-only  (test the saved model again)
"""
import json
import random
import sys
import time
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "models" / "muril-base-cased"
OUT = HERE / "muril_picker"
sys.path.insert(0, str(HERE))
from lists import LABELS, LISTS, SINGLE  # noqa: E402

DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
MAX_LEN, BATCH, EPOCHS, LR = 512, 8, 3, 3e-5


def vector(ticks):
    v = torch.zeros(len(LABELS))
    for field, items in ticks.items():
        for i in items:
            v[LABELS.index(f"{field}: {i}")] = 1
    return v


def decide(p):
    """Probabilities -> ticks. One choice for the main problem and for how awake; at most what is above 0.5 elsewhere."""
    out = {}
    for field, items in LISTS.items():
        probs = [(i, float(p[LABELS.index(f"{field}: {i}")])) for i in items]
        if field in SINGLE:
            best = max(probs, key=lambda x: x[1])
            out[field] = [best[0]] if best[1] > 0.5 else []
        else:
            out[field] = [i for i, q in probs if q > 0.5]
    return out


def train():
    rows = [json.loads(line) for line in (HERE / "train.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    tok = AutoTokenizer.from_pretrained(BASE)
    model = AutoModelForSequenceClassification.from_pretrained(BASE, num_labels=len(LABELS), problem_type="multi_label_classification").to(DEVICE)
    lengths = sorted(len(tok(r["text"])["input_ids"]) for r in rows[:400])
    print(f"{len(rows)} training handovers; word pieces per handover: median {lengths[len(lengths) // 2]}, longest {lengths[-1]} (cut at {MAX_LEN})")
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.01)
    steps = EPOCHS * ((len(rows) + BATCH - 1) // BATCH)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, s / (0.06 * steps)) * max(0.0, (steps - s) / steps))
    r, step, t0 = random.Random(7), 0, time.time()
    model.train()
    for epoch in range(EPOCHS):
        r.shuffle(rows)
        for i in range(0, len(rows), BATCH):
            b = rows[i:i + BATCH]
            enc = tok([x["text"] for x in b], truncation=True, max_length=MAX_LEN, padding=True, return_tensors="pt").to(DEVICE)
            loss = model(**enc, labels=torch.stack([vector(x["ticks"]) for x in b]).to(DEVICE)).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(), sched.step(), opt.zero_grad()
            step += 1
            if step % 50 == 0:
                print(f"epoch {epoch + 1}/{EPOCHS} step {step}/{steps} loss {loss.item():.4f} ({(time.time() - t0) / 60:.1f} min)", flush=True)
    OUT.mkdir(exist_ok=True)
    model.save_pretrained(OUT), tok.save_pretrained(OUT)
    print(f"Saved in {OUT}")


def score(right, ticks):
    s = {"missed": [], "invented": [], "not given listed": []}
    for field in LISTS:
        want = set(right[field])
        ok = want | set(right["also"].get(field, []))
        got = set(ticks.get(field) or [])
        s["missed"] += [f"{field}: {x}" for x in sorted(want - got)]
        s["invented"] += [f"{field}: {x}" for x in sorted(got - ok)]
    s["not given listed"] = [x for x in right["not_given"] if x in (ticks.get("interventions") or [])]
    return s


def test():
    tok = AutoTokenizer.from_pretrained(OUT)
    model = AutoModelForSequenceClassification.from_pretrained(OUT).to(DEVICE).eval()
    cases = json.loads((HERE.parent / "llm_test" / "cases_all.json").read_text(encoding="utf-8"))["cases"]
    by, saved = {}, []
    for c in cases:
        t0 = time.time()
        with torch.no_grad():
            enc = tok(c["text"], truncation=True, max_length=MAX_LEN, return_tensors="pt").to(DEVICE)
            p = torch.sigmoid(model(**enc).logits[0]).cpu()
        ticks, s = decide(p), None
        s = score(c["right"], ticks)
        t = by.setdefault(c["language"], {"cases": 0, "wanted": 0, "missed": 0, "invented": 0, "not given listed": 0})
        t["cases"] += 1
        t["wanted"] += sum(len(c["right"][f]) for f in LISTS)
        for k in ("missed", "invented", "not given listed"):
            t[k] += len(s[k])
        print(f"{c['id']:20} ({time.time() - t0:.2f} s) WRONG {s['invented']} | NOT GIVEN LISTED {s['not given listed']} | MISSED {s['missed']}")
        saved.append({"case": c["id"], "language": c["language"], "ticks": ticks, "score": s})
    print("\nBY LANGUAGE (compare: Gemma 4 E4B got 125 of 149 right, 32 wrong ticks, 2 not-given listed)")
    tot = {"wanted": 0, "missed": 0, "invented": 0, "not given listed": 0}
    for lang, t in sorted(by.items()):
        print(f"{lang}: {t['wanted'] - t['missed']} of {t['wanted']} right, {t['invented']} wrong ticks, {t['not given listed']} not-given listed")
        for k in tot:
            tot[k] += t[k]
    print(f"ALL: {tot['wanted'] - tot['missed']} of {tot['wanted']} right, {tot['invented']} wrong ticks, {tot['not given listed']} not-given listed")
    out = HERE.parent / "llm_test" / "results" / f"picker_{time.strftime('%Y-%m-%d_%H%M%S')}_muril.json"
    out.write_text(json.dumps({"model": "MuRIL list picker", "by_language": by, "total": tot, "answers": saved}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Saved {out.name}. Tell Claude: done")


if __name__ == "__main__":
    if "--test-only" not in sys.argv:
        train()
    test()
