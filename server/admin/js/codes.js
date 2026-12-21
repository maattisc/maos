// codes.js: the codes of packs (docs/MPACK.md) in the browser, for maOS
// Admin: XXXX-XXXX-XXXX, 12 symbols of Crockford's base32 (its end may be chosen), kept only as
// a hash (PBKDF2-SHA256 of the normalised code, salt = the pack's id). The
// same rules as the server's (normalize_code, code_hash) and the console's
// (Codes.java), held together by server/tests/codes.tsv (tools/ci/js-test.mjs).

export const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';   // no I, L, O, U
export const ROUNDS = 100000;

// The code's 12 symbols whatever the case, dashes and spaces, O read as 0 and
// I or L as 1 (an old card's "MAOS-" in front is still read); null if it is not one.
export function normalizeCode(text) {
  let s = String(text == null ? '' : text).replace(/[^0-9A-Za-z]/g, '').toUpperCase();
  if (s.length === 16 && (s.startsWith('MAOS') || s.startsWith('MA0S'))) s = s.slice(4);
  s = s.replace(/O/g, '0').replace(/[IL]/g, '1');
  return s.length === 12 && [...s].every((c) => ALPHABET.includes(c)) ? s : null;
}

// The end chosen for a code ("Z3RO", or all 12 symbols): its symbols, read as
// a code is (O as 0, I and L as 1); an Error if it cannot end one.
export function codeEnd(text) {
  const s = String(text == null ? '' : text).replace(/[^0-9A-Za-z]/g, '').toUpperCase().replace(/O/g, '0').replace(/[IL]/g, '1');
  if (s.length > 12 || ![...s].every((c) => ALPHABET.includes(c))) throw new Error('fin du code : 12 lettres ou chiffres au plus, sans U');
  return s;
}

// A new code, as people see it: random (a secure source; never Math.random),
// or ending with the end chosen.
export function makeCode(end = '') {
  const e = codeEnd(end);
  const bytes = crypto.getRandomValues(new Uint8Array(12 - e.length));
  const s = [...bytes].map((b) => ALPHABET[b & 31]).join('') + e;   // 256 = 8 x 32: no bias
  return `${s.slice(0, 4)}-${s.slice(4, 8)}-${s.slice(8)}`;
}

// "pbkdf2$<rounds>$<hex>" of a code for a pack.
export async function codeHash(code, packId, rounds = ROUNDS) {
  const norm = normalizeCode(code);
  if (!norm) throw new Error('not a maOS code');
  const enc = new TextEncoder();
  const key = await crypto.subtle.importKey('raw', enc.encode(norm), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: enc.encode(packId), iterations: rounds }, key, 256);
  return `pbkdf2$${rounds}$` + [...new Uint8Array(bits)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export async function codeMatches(code, packId, stored) {
  const m = /^pbkdf2\$(\d{1,7})\$([0-9a-f]{64})$/.exec(String(stored || ''));
  if (!m || !normalizeCode(code)) return false;
  return (await codeHash(code, packId, Number(m[1]))) === stored;
}
