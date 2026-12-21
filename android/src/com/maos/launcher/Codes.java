package com.maos.launcher;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.SecretKeyFactory;
import javax.crypto.spec.PBEKeySpec;

/**
 * The codes of packs (docs/MPACK.md): XXXX-XXXX-XXXX, any 12 letters or
 * digits. The console never makes one: it checks a code typed or
 * scanned against the hashes a pack carries (PBKDF2-SHA256 of the normalised
 * code, salt = the pack's id). The same rules as the server's
 * (normalize_code, code_hash) and maOS Admin's, held together by the test
 * vectors in server/tests/codes.tsv (tools/ci/CodesTest.java).
 *
 * Plain Java (no Android class): the CI runs its test on a PC's Java.
 */
final class Codes {

    private static final Pattern HASH = Pattern.compile("^pbkdf2\\$(\\d{1,7})\\$([0-9a-f]{64})$");

    private Codes() { }

    /** What a code's hash is made of: its 12 letters or digits whatever the
     *  case, dashes and spaces, O read as 0 and I or L as 1 (so a code typed
     *  either way opens); null if not a code. */
    static String normalize(String text) {
        if (text == null) return null;
        String s = text.replaceAll("[^0-9A-Za-z]", "").toUpperCase(Locale.ROOT);
        return s.length() == 12 ? s.replace('O', '0').replace('I', '1').replace('L', '1') : null;
    }

    /** "pbkdf2$<rounds>$<hex>" of a code for a pack. */
    static String hash(String code, String packId, int rounds) throws Exception {
        String norm = normalize(code);
        if (norm == null) throw new IllegalArgumentException("not a maOS code");
        PBEKeySpec spec = new PBEKeySpec(norm.toCharArray(), packId.getBytes(StandardCharsets.UTF_8), rounds, 256);
        byte[] key = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).getEncoded();
        StringBuilder hex = new StringBuilder();
        for (byte b : key) hex.append(String.format(Locale.ROOT, "%02x", b & 0xff));
        return "pbkdf2$" + rounds + "$" + hex;
    }

    /** True when this code is the one a pack stores (its hash). */
    static boolean matches(String code, String packId, String stored) {
        Matcher m = HASH.matcher(stored == null ? "" : stored);
        if (!m.matches() || normalize(code) == null) return false;
        try {
            String mine = hash(code, packId, Integer.parseInt(m.group(1)));
            return MessageDigest.isEqual(mine.getBytes(StandardCharsets.US_ASCII), stored.getBytes(StandardCharsets.US_ASCII));
        } catch (Exception e) {
            return false;
        }
    }
}
