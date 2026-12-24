// The small list picker (round2/picker.py) in the browser. Same steps as scikit-learn's TfidfVectorizer(analyzer="char_wb",
// ngram_range=(2, 5), sublinear_tf=True) and the yes/no lines, so the phone ticks exactly what the Mac test ticked.
export function makePicker(p) {
  const index = new Map(p.terms.map((t, i) => [t, i]));
  const [lo, hi] = p.ngram;
  const grams = (text) => {
    const out = [];
    for (let w of text.toLowerCase().replace(/\s\s+/g, ' ').split(/\s+/).filter(Boolean)) {
      w = ` ${w} `;
      for (let n = lo; n <= hi; n++) {
        let at = 0;
        out.push(w.slice(at, at + n));
        while (at + n < w.length) { at++; out.push(w.slice(at, at + n)); }
        if (at === 0) break; // a word shorter than n is counted once
      }
    }
    return out;
  };
  return (text) => {
    const counts = new Map();
    for (const g of grams(text)) { const i = index.get(g); if (i !== undefined) counts.set(i, (counts.get(i) || 0) + 1); }
    const x = [...counts].map(([i, c]) => [i, (1 + Math.log(c)) * p.idf[i]]);
    const norm = Math.hypot(...x.map(([, v]) => v)) || 1;
    const probs = p.labels.map((_, j) => {
      let z = p.bias[j];
      for (const [i, v] of x) z += (v / norm) * p.weights[j][i] * p.scale[j];
      return 1 / (1 + Math.exp(-z));
    });
    const out = {};
    p.labels.forEach((label, j) => {
      const [field, item] = label.split(': ');
      (out[field] ??= []).push([item, probs[j]]);
    });
    const ticks = {};
    for (const [field, list] of Object.entries(out)) {
      if (p.single.includes(field)) { const b = list.reduce((a, c) => (c[1] > a[1] ? c : a)); ticks[field] = b[1] > p.threshold ? [b[0]] : []; }
      else ticks[field] = list.filter(([, q]) => q > p.threshold).map(([i]) => i);
    }
    return { ticks, probs };
  };
}
