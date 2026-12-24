"""The small list picker that goes on the phone: letter patterns (2 to 5 letters inside each word) + one yes/no line per tap-list item.
Trains on round2/train.jsonl (made-up handovers), picks the tick threshold on kept-aside made-up handovers, tests on the 25 real
transcripts, and writes phone_test/site/picker.json for the phone page (int8 weights, about 10 MB).

    python round2/picker.py
"""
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

FEATURES = 60000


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


def main():
    rows = [json.loads(x) for x in (HERE / "train.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    random.Random(1).shuffle(rows)
    held, rows = rows[:300], rows[300:]
    Y = np.array([[int(i in r["ticks"][f]) for f, items in LISTS.items() for i in items] for r in rows])
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, max_features=FEATURES)
    X = vec.fit_transform([r["text"] for r in rows])
    models = [LogisticRegression(C=4, max_iter=2000, class_weight="balanced").fit(X, Y[:, j]) for j in range(len(LABELS))]
    W = np.stack([m.coef_[0] for m in models])  # labels x features
    b = np.array([m.intercept_[0] for m in models])
    # int8 weights, one scale per label; predictions below use exactly these rounded weights
    scale = np.abs(W).max(1) / 127
    Wq = np.round(W / scale[:, None]).astype(np.int8)

    def probs(texts):
        Xt = vec.transform(texts)
        z = Xt @ (Wq.astype(np.float32) * scale[:, None]).T + b
        return 1 / (1 + np.exp(-np.asarray(z)))

    def f1(p, rs, t):
        tp = fp = fn = 0
        for q, r in zip(p, rs):
            got = {f"{k}: {v}" for k, vs in decide(q, t).items() for v in vs}
            want = {f"{k}: {v}" for k, vs in r["ticks"].items() for v in vs}
            tp += len(got & want); fp += len(got - want); fn += len(want - got)
        return 2 * tp / max(1, 2 * tp + fp + fn)

    ph = probs([r["text"] for r in held])
    best, threshold = max((f1(ph, held, t), t) for t in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9))
    print(f"made-up kept-aside F1 {best:.3f} at threshold {threshold}")
    cases = json.loads((HERE.parent / "llm_test" / "cases_all.json").read_text(encoding="utf-8"))["cases"]
    pc = probs([c["text"] for c in cases])
    by, saved = {}, []
    for c, q in zip(cases, pc):
        ticks, right = decide(q, threshold), c["right"]
        t = by.setdefault(c["language"], {"cases": 0, "wanted": 0, "missed": 0, "invented": 0, "not given listed": 0})
        t["cases"] += 1
        for field in LISTS:
            want, ok, got = set(right[field]), set(right[field]) | set(right["also"].get(field, [])), set(ticks[field])
            t["wanted"] += len(want); t["missed"] += len(want - got); t["invented"] += len(got - ok)
        t["not given listed"] += len([x for x in right["not_given"] if x in ticks["interventions"]])
        saved.append({"case": c["id"], "language": c["language"], "ticks": ticks, "probs": [round(float(x), 4) for x in q]})
    tot = {k: sum(v[k] for v in by.values()) for k in ("wanted", "missed", "invented", "not given listed")}
    for lang, v in sorted(by.items()):
        print(f"{lang}: {v['wanted'] - v['missed']} of {v['wanted']} right, {v['invented']} wrong ticks, {v['not given listed']} not-given listed")
    print(f"ALL: {tot['wanted'] - tot['missed']} of {tot['wanted']} right, {tot['invented']} wrong ticks, {tot['not given listed']} not-given listed")
    out = HERE.parent / "llm_test" / "results" / "picker_small_latest.json"
    out.write_text(json.dumps({"model": "small simple picker", "threshold": threshold, "by_language": by, "total": tot, "answers": saved}, ensure_ascii=False, indent=1), encoding="utf-8")
    vocab = vec.vocabulary_
    terms = [None] * len(vocab)
    for term, i in vocab.items():
        terms[i] = term
    phone = {"about": "Small list picker for the offline fallback. Made from made-up handovers only (round2/gen.py). Research.",
             "ngram": [2, 5], "labels": LABELS, "single": sorted(SINGLE), "threshold": threshold,
             "terms": terms, "idf": [round(float(x), 5) for x in vec.idf_], "bias": [round(float(x), 6) for x in b],
             "scale": [float(x) for x in scale], "weights": [Wq[j].tolist() for j in range(len(LABELS))]}
    p = HERE.parent / "phone_test" / "site" / "picker.json"
    p.write_text(json.dumps(phone, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"phone file {p.name}: {p.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
