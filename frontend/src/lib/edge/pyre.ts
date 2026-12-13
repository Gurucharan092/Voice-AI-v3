/**
 * Python-compatible regular expressions for the on-device parser.
 *
 * The backend parser uses Python's `re`, where \b and \w know about Tamil and Hindi letters. In
 * JavaScript they only know A-Z, 0-9 and _, so a ported pattern could split a Tamil word in the
 * middle. py() rewrites \b, \w and \W to Unicode classes, so the same pattern text behaves the same
 * on the phone as on the server (checked by `npm run test:edge`).
 */

const W = '[\\p{L}\\p{N}_]';
const NOT_W = '[^\\p{L}\\p{N}_]';
const BOUNDARY = `(?:(?<=${W})(?!${W})|(?<!${W})(?=${W}))`;

const cache = new Map<string, RegExp>();

/** Compile Python regex text. flags: 'i' (IGNORECASE) and/or 'g' (for replace / matchAll). */
export function py(source: string, flags = ''): RegExp {
  const key = `${flags}/${source}`;
  let re = cache.get(key);
  if (!re) {
    const translated = source.replace(/\\([bwW])/g, (_m, c: string) =>
      c === 'b' ? BOUNDARY : c === 'w' ? W : NOT_W,
    );
    re = new RegExp(translated, `${flags}u`);
    cache.set(key, re);
  }
  re.lastIndex = 0;
  return re;
}

/** re.escape for use inside a pattern */
export function esc(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
}

/** re.search: first match or null */
export function search(source: string, text: string, flags = ''): RegExpExecArray | null {
  return py(source, flags.replace('g', '')).exec(text);
}

/** re.sub with a string (Python \1 / \g<1> group references) or a function */
export function sub(
  source: string,
  repl: string | ((m: RegExpExecArray) => string),
  text: string,
  flags = '',
): string {
  const re = py(source, flags.includes('g') ? flags : `${flags}g`);
  return text.replace(re, (...args: unknown[]) => {
    // Rebuild an exec-style match array from replace()'s arguments
    const named = typeof args[args.length - 1] === 'object' ? 1 : 0;
    const groups = args.slice(0, args.length - 2 - named) as (string | undefined)[];
    const m = Object.assign([...groups], { index: args[args.length - 2 - named] as number, input: text }) as unknown as RegExpExecArray;
    if (typeof repl === 'function') return repl(m);
    return repl.replace(/\\g<(\d+)>|\\(\d)/g, (_x, a: string | undefined, b: string | undefined) => m[Number(a ?? b)] ?? '');
  });
}

/** Python's re.IGNORECASE `x in text` helper for plain substrings */
export function includesAny(text: string, words: readonly string[]): boolean {
  return words.some((w) => text.includes(w));
}

/** Python float formatting: 38 -> "38.0", 38.5 -> "38.5" */
export function pyFloat(x: number): string {
  return Number.isInteger(x) ? `${x}.0` : String(x);
}
