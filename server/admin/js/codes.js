// codes.js: the codes of packs (docs/MPACK.md) in the browser, for maOS
// Admin: XXXX-XXXX-XXXX, any 12 letters or digits, typed or drawn at random,
// kept only as a hash (PBKDF2-SHA256 of the normalised code, salt = the
// pack's id). The same rules as the server's (code_text, normalize_code,
// code_hash) and the console's (Codes.java), held together by
// server/tests/codes.tsv (tools/ci/js-test.mjs).

export const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';   // drawn codes: no I, L, O, U, never misread
export const ROUNDS = 100000;

// A code as it is written, XXXX-XXXX-XXXX in capitals (whatever the case,
// dashes and spaces typed); null if it is not 12 letters or digits.
export function codeText(text) {
  const s = String(text == null ? '' : text).replace(/[^0-9A-Za-z]/g, '').toUpperCase();
  return s.length === 12 ? `${s.slice(0, 4)}-${s.slice(4, 8)}-${s.slice(8)}` : null;
}

// What a code's hash is made of: its 12 symbols, O read as 0 and I or L as 1
// (so a code typed either way opens); null if it is not a code.
export function normalizeCode(text) {
  const s = codeText(text);
  return s ? s.replace(/-/g, '').replace(/O/g, '0').replace(/[IL]/g, '1') : null;
}

// A code drawn at random, as people see it (a secure source; never Math.random).
export function makeCode() {
  const s = [...crypto.getRandomValues(new Uint8Array(12))].map((b) => ALPHABET[b & 31]).join('');   // 256 = 8 x 32: no bias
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
