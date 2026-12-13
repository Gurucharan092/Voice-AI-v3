/**
 * Recording -> 16 kHz mono WAV, in the browser.
 *
 * Used when the server's own Whisper is transcribing but its computer cannot decode webm / mp4
 * (on Windows, Smart App Control can block the PyAV / FFmpeg DLLs). WAV needs no decoder: Python
 * reads it with its built-in wave module. 16 kHz mono is what Whisper uses anyway, so nothing is
 * lost; the file is about 32 KB per second (~0.6 MB for a 20 s handover).
 */
const RATE = 16000;

export function isWav(blob: Blob): boolean {
  return blob.type === 'audio/wav' || blob.type === 'audio/x-wav';
}

export async function toWav16k(blob: Blob): Promise<Blob> {
  const Ctx =
    window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const ctx = new Ctx();
  let decoded: AudioBuffer;
  try {
    decoded = await ctx.decodeAudioData(await blob.arrayBuffer());
  } finally {
    void ctx.close();
  }
  // A one-channel offline context mixes stereo down and resamples to 16 kHz in one pass
  const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * RATE)), RATE);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const pcm = (await offline.startRendering()).getChannelData(0);

  const view = new DataView(new ArrayBuffer(44 + pcm.length * 2));
  const ascii = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  ascii(0, 'RIFF');
  view.setUint32(4, 36 + pcm.length * 2, true);
  ascii(8, 'WAVE');
  ascii(12, 'fmt ');
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true); // bytes per second
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  ascii(36, 'data');
  view.setUint32(40, pcm.length * 2, true);
  for (let i = 0; i < pcm.length; i++) {
    const v = Math.max(-1, Math.min(1, pcm[i]));
    view.setInt16(44 + i * 2, v < 0 ? v * 0x8000 : v * 0x7fff, true);
  }
  return new Blob([view], { type: 'audio/wav' });
}

/** Convert when needed; on any failure keep the original recording. */
export async function maybeWav(blob: Blob, extension: string, wanted: boolean): Promise<{ blob: Blob; extension: string }> {
  if (!wanted || isWav(blob) || blob.size < 1000) return { blob, extension };
  try {
    return { blob: await toWav16k(blob), extension: 'wav' };
  } catch {
    return { blob, extension };
  }
}
