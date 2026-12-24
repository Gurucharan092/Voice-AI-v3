registerProcessor('mic', class extends AudioWorkletProcessor {
  constructor() { super(); this.kept = new Float32Array(3200); this.at = 0; this.port.onmessage = () => { this.flush(); this.port.postMessage(null); }; }
  flush() { if (this.at) { const part = this.kept.slice(0, this.at); this.at = 0; this.port.postMessage(part, [part.buffer]); } }
  process([input]) {
    const x = input[0];
    if (x) for (let i = 0; i < x.length; i++) { this.kept[this.at++] = x[i]; if (this.at === this.kept.length) this.flush(); }
    return true;
  }
});
