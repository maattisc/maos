package com.maos.launcher;

import android.content.Context;
import android.util.Log;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import org.json.JSONObject;

/**
 * The emulators (libretro cores) maOS has pinned: tools/cores/cores.json,
 * copied into the APK as assets/cores.json. Each core is a copy of
 * libretro's build in a GitHub release of maOS ("cores-<date>"), checked by
 * its SHA-256, so the console and the Dock run the same build
 * (docs/DOCKED.md, rule 3; tools/cores/pin-cores.py).
 *
 * A core not in the list (or an APK without it) comes from libretro's
 * nightly builds, as before. A core already on the console is kept: its save
 * states keep working.
 */
final class Cores {
    private Cores() { }

    /** Where to get a core and what it must be. */
    static final class Pin {
        final String url, sha256;
        Pin(String url, String sha256) { this.url = url; this.sha256 = sha256; }
    }

    /** The pinned build of a core for this phone's ABI, or null. */
    static Pin pinned(Context ctx, String core, String abi) {
        try (InputStream in = ctx.getAssets().open("cores.json")) {
            JSONObject list = new JSONObject(new String(readAll(in), "UTF-8"));
            JSONObject c = list.getJSONObject("cores").optJSONObject(core);
            JSONObject f = c == null ? null : c.getJSONObject("files").optJSONObject(abi);
            if (f == null) return null;
            String url = "https://github.com/" + list.getString("repo") + "/releases/download/"
                    + list.getString("release") + "/" + f.getString("file");
            return new Pin(url, f.getString("sha256"));
        } catch (Exception e) {
            Log.i("maOS", "cores: no pinned " + core + " (" + e + ")");
            return null;
        }
    }

    /** True when the file is what the pin says. */
    static boolean matches(File file, String sha256) throws IOException {
        try (InputStream in = new FileInputStream(file)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[64 * 1024];
            for (int n; (n = in.read(buf)) > 0; ) digest.update(buf, 0, n);
            StringBuilder hex = new StringBuilder();
            for (byte b : digest.digest()) hex.append(String.format("%02x", b));
            return hex.toString().equalsIgnoreCase(sha256);
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    private static byte[] readAll(InputStream in) throws IOException {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
        return out.toByteArray();
    }
}
