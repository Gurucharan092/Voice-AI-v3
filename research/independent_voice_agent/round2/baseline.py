"""A very small list picker for comparison: letter-pattern counts + one yes/no line per list item (no neural network).
Trains in seconds on the same made-up data; tests on the 25 real transcripts. Research only."""
import json
import random
import sys
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lists import LABELS, LISTS, SINGLE  # noqa: E402

rows = [json.loads(x) for x in (HERE / "train.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
random.Random(1).shuffle(rows)
held, rows = rows[:300], rows[300:]
Y = np.array([[1 if f"{f}: {i}" in {f"{k}: {v}" for k, vs in r["ticks"].items() for v in vs} else 0 for f, items in LISTS.items() for i in items] for r in rows])
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, max_features=300000)
X = vec.fit_transform([r["text"] for r in rows])
models = [LogisticRegression(C=4, max_iter=2000, class_weight="balanced").fit(X, Y[:, j]) for j in range(len(LABELS))]


def probs(texts):
    Xt = vec.transform(texts)
    return np.stack([m.predict_proba(Xt)[:, 1] for m in models], 1)


def decide(p, t):
    out = {}
    for field, items in LISTS.items():
        pr = [(i, p[LABELS.index(f"{field}: {i}")]) for i in items]
        if field in SINGLE:
            b = max(pr, key=lambda x: x[1])
            out[field] = [b[0]] if b[1] > t else []
        else:
            out[field] = [i for i, q in pr if q > t]
    return out


def f1(p, rows, t):
    tp = fp = fn = 0
    for q, r in zip(p, rows):
        got = {f"{k}: {v}" for k, vs in decide(q, t).items() for v in vs}
        want = {f"{k}: {v}" for k, vs in r["ticks"].items() for v in vs}
        tp += len(got & want); fp += len(got - want); fn += len(want - got)
    return 2 * tp / max(1, 2 * tp + fp + fn)


ph = probs([r["text"] for r in held])
best = max((f1(ph, held, t), t) for t in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9))
print(f"made-up kept-aside F1 {best[0]:.3f} at threshold {best[1]}")
cases = json.loads((HERE.parent / "llm_test" / "cases_all.json").read_text(encoding="utf-8"))["cases"]
pc = probs([c["text"] for c in cases])
by = {}
for c, q in zip(cases, pc):
    ticks, right = decide(q, best[1]), c["right"]
    t = by.setdefault(c["language"], [0, 0, 0, 0])
    for field in LISTS:
        want, ok, got = set(right[field]), set(right[field]) | set(right["also"].get(field, [])), set(ticks[field])
        t[0] += len(want); t[1] += len(want - got); t[2] += len(got - ok)
    t[3] += len([x for x in right["not_given"] if x in ticks["interventions"]])
tot = [sum(v[i] for v in by.values()) for i in range(4)]
for l, v in sorted(by.items()):
    print(f"{l}: {v[0] - v[1]} of {v[0]} right, {v[2]} wrong ticks, {v[3]} not-given listed")
print(f"ALL: {tot[0] - tot[1]} of {tot[0]} right, {tot[2]} wrong ticks, {tot[3]} not-given listed")
