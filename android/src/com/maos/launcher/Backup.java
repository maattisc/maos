package com.maos.launcher;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Game saves kept on the household's maOS server (server/maos-server.py),
 * when the console is linked to one. Optional: without a server nothing
 * happens and saves stay on the console only.
 *
 * Linked by its camera (ScanActivity reads the server's QR code, a one-time
 * code that pairAsync trades for the key: POST /v1/pair), or by cable
 * (tools/link-server.ps1):
 *   adb shell am start -n com.maos.launcher/.MainActivity
 *       --es maos_server_url https://... --es maos_server_key <key>
 *   adb shell am start -n com.maos.launcher/.MainActivity --ez maos_server_forget true
 * The key is never shown and stays in maOS's private settings; the interface
 * never sees it.
 *
 * Backup: every save file of every profile (saves/<profile>/, top level)
 * that the server does not have, or has older, is sent; after each game,
 * at maOS start and on demand. The profiles (names, colours) go too, so
 * a reset console finds its players back. A save deleted on the console is
 * deleted on the server (which keeps it aside). A save deleted in maOS Admin
 * is deleted here at the next backup, if it is still that very copy.
 * Restore (on demand, admin): every save the server has and the console
 * does not is downloaded; nothing on the console is ever overwritten.
 *
 * A profile linked to a member of the family also has its games' own saves in
 * step with the other consoles (FamilySaves). The copy above stays, as before.
 *
 * The family (docs/MEMBERS.md): the server's members, their unlocks and
 * their avatars (faces, kept in the server's vault) are copied to the
 * console with each backup or when asked (familyAsync): files/members/,
 * family.json and avatars/<id>.<png|jpg|webp>. A console that leaves its
 * server forgets them.
 *
 * Events to the interface as window.maosServerEvent(json): the state()
 * JSON, plus "profiles" after a restore, "family": true when the family
 * changed on the console, and what the interface confirms at a backup's end:
 * "sent", how many saves made here the server now has; after a game,
 * "waiting": true, one is not there yet.
 */
final class Backup {

    interface Listener { void onEvent(String json); }

    private final Context ctx;
    private final Listener listener;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private volatile boolean busy;
    private volatile String error = "";

    private final FamilySaves family;

    Backup(Context ctx, Listener listener) {
        this.ctx = ctx.getApplicationContext();
        this.listener = listener;
        File home = ctx.getExternalFilesDir(null);         // Games.home is set later
        this.family = new FamilySaves(home != null ? home : Games.maosDir(), Games.maosDir(), (method, path, body, headers) -> {
            try {
                return call(method, path, body, headers);
            } catch (HttpError e) {
                throw new FamilySaves.Refused(e.code);
            }
        });
    }

    private SharedPreferences prefs() {
        return ctx.getSharedPreferences("maos", Context.MODE_PRIVATE);
    }

    String url() { return prefs().getString("serverUrl", ""); }
    String key() { return prefs().getString("serverKey", ""); }
    boolean linked() { return !url().isEmpty() && !key().isEmpty(); }

    // ------------------------------------------------------------ Linking ----

    /** From the PC (MainActivity.readToken). An https address, or http on this phone for tests. */
    void link(String url, String key) {
        url = url.trim().replaceAll("/+$", "");
        if (!(url.startsWith("https://") || url.startsWith("http://127.0.0.1") || url.startsWith("http://localhost"))
                || key.trim().isEmpty()) {
            Log.w("maOS", "server: not linked (an https:// address and a key are needed)");
            return;
        }
        prefs().edit().putString("serverUrl", url).putString("serverKey", key.trim())
                .remove("serverConsole").remove("serverLast")
                .remove("serverProfilesSent").putBoolean("serverProfilesLook", true).apply();
        error = "";
        backupAsync();
    }

    /** The code of the server's QR code (ScanActivity) traded for this console's
     *  key; then linked as by cable. Says how it went as maosServerEvent with
     *  "paired" (the console's name) or "pairError" ("expired", "wait", "network"). */
    void pairAsync(String url, String code) {
        worker.execute(() -> {
            try {
                byte[] body = new JSONObject().put("code", code).put("device", device()).toString().getBytes(StandardCharsets.UTF_8);
                JSONObject got = new JSONObject(new String(post(url + "/v1/pair", body), StandardCharsets.UTF_8));
                link(url, got.getString("key"));
                emitPair("paired", got.optString("console"));
            } catch (HttpError e) {
                emitPair("pairError", e.code == 401 ? "expired" : e.code == 429 ? "wait" : "network");
            } catch (Exception e) {
                Log.w("maOS", "server: pairing: " + e);
                emitPair("pairError", "network");
            }
        });
    }

    /** A pack's code no pack on the console opens: asked to the server
     *  (POST /v1/redeem, docs/MPACK.md). The same answers as Packs.redeem, with
     *  "server": true and the number of games and apps to install from it;
     *  null without a server. Called off the UI thread. */
    String redeem(String code) {
        if (!linked()) return null;
        try {
            byte[] body = new JSONObject().put("code", code).toString().getBytes(StandardCharsets.UTF_8);
            JSONObject got = new JSONObject(new String(call("POST", "/v1/redeem", body, 0), StandardCharsets.UTF_8));
            JSONArray items = got.optJSONArray("items");
            return new JSONObject().put("state", "unlocked").put("id", got.optString("id")).put("name", got.optString("name"))
                    .put("server", true).put("count", items != null ? items.length() : 0).toString();
        } catch (HttpError e) {
            String what = e.code == 409 ? "used" : e.code == 410 ? "expired" : e.code == 429 ? "wait"
                    : e.code == 404 || e.code == 400 ? "unknown" : "network";
            return "{\"error\":\"" + what + "\"}";
        } catch (Exception e) {
            Log.w("maOS", "server: code: " + e);
            return "{\"error\":\"network\"}";
        }
    }

    private void emitPair(String field, String value) {
        try {
            JSONObject o = new JSONObject(state());
            o.put(field, value);
            listener.onEvent(o.toString());
        } catch (Exception ignored) { /* nothing to tell */ }
    }

    /**
     * Which phone this is, for the server (header X-Maos-Device, and the
     * pairing): a phone linked again, or reset, takes its earlier console back
     * instead of becoming a second one. A hash of the serial number (readable
     * by maOS as the device owner; it survives a reset), else of Android's id
     * for maOS; never the number itself. "" when neither can be read.
     */
    String device() {
        if (device != null) return device;
        String id = null;
        try { id = android.os.Build.getSerial(); } catch (Exception ignored) { /* not allowed */ }
        if (id == null || id.isEmpty() || android.os.Build.UNKNOWN.equals(id)) {
            id = android.provider.Settings.Secure.getString(ctx.getContentResolver(), android.provider.Settings.Secure.ANDROID_ID);
        }
        if (id == null || id.isEmpty()) return device = "";
        try {
            byte[] h = java.security.MessageDigest.getInstance("SHA-256").digest(("maos-device:" + id).getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < 16; i++) b.append(String.format("%02x", h[i]));
            return device = b.toString();
        } catch (Exception e) {
            return device = "";
        }
    }
    private volatile String device;

    /** A POST without the console's key (it has none yet): the pairing. */
    private static byte[] post(String url, byte[] body) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        try {
            c.setConnectTimeout(15000);
            c.setReadTimeout(30000);
            c.setRequestMethod("POST");
            c.setRequestProperty("Content-Type", "application/json");
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(body.length);
            try (OutputStream out = c.getOutputStream()) {
                out.write(body);
            }
            int code = c.getResponseCode();
            if (code / 100 != 2) throw new HttpError(code);
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] b = new byte[4096];
                for (int n; (n = in.read(b)) > 0; ) buf.write(b, 0, n);
            }
            return buf.toByteArray();
        } finally {
            c.disconnect();
        }
    }

    void forget() {
        prefs().edit().remove("serverUrl").remove("serverKey").remove("serverConsole").remove("serverLast").apply();
        error = "";
        boolean had = new File(familyDir(), "family.json").exists();
        deleteTree(familyDir());           // no server, no family: its faces leave the console
        emit(null);
        if (had) emitFamily();
    }

    /** {"linked", "host", "console", "busy", "last": ms of the last backup, "error"}; never the key. */
    String state() {
        try {
            JSONObject o = new JSONObject().put("linked", linked());
            if (linked()) {
                o.put("host", new URL(url()).getHost());
                o.put("console", prefs().getString("serverConsole", ""));
                o.put("busy", busy);
                o.put("last", prefs().getLong("serverLast", 0));
                o.put("error", error);
            }
            return o.toString();
        } catch (Exception e) {
            return "{\"linked\":false}";
        }
    }

    private void emit(JSONArray profiles) { emit(profiles, 0, false); }

    private void emit(JSONArray profiles, int sent, boolean waiting) {
        try {
            JSONObject o = new JSONObject(state());
            if (waiting) o.put("waiting", true);
            else if (sent > 0) o.put("sent", sent);
            if (profiles != null) o.put("profiles", profiles);
            listener.onEvent(o.toString());
        } catch (Exception ignored) { /* nothing to tell */ }
    }

    // ------------------------------------------------------------- Backup ----

    /** The interface's profiles (JSON list), sent with the next backup. */
    void setProfiles(String json) {
        try {
            new JSONArray(json);
        } catch (Exception e) {
            return;
        }
        if (json.equals(prefs().getString("serverProfiles", ""))) return;
        prefs().edit().putString("serverProfiles", json).putBoolean("serverProfilesSent", false).apply();
        backupAsync();
    }

    void backupAsync() {
        if (!linked()) return;
        worker.execute(() -> run("backup", this::backup));
    }

    /** Back from a game: its saves to the server, and said when they cannot go. */
    void afterGameAsync() {
        if (!linked()) return;
        worker.execute(() -> run("game", this::backup));
    }

    void restoreAsync() {
        if (!linked()) return;
        worker.execute(() -> run("restore", this::restore));
    }

    /** A save deleted on the console: deleted on the server too (kept aside there). */
    void deleteAsync(String profile, String path) {
        if (!linked() || !Games.safeName(profile) || !Games.safeName(path)) return;
        family.deleted(profile, path);
        worker.execute(() -> run("delete", () -> {
            call("DELETE", "/v1/saves/" + enc(profile) + "/" + enc(path), null, 0);
            call("DELETE", "/v1/saves/" + enc(profile) + "/" + enc(path + ".png"), null, 0);
            familySaves();
            return null;
        }));
    }

    private interface Job { JSONArray run() throws Exception; }

    private void run(String what, Job job) {
        busy = true;
        emit(null);
        JSONArray profiles = null;
        long last = prefs().getLong("serverLast", 0);
        sent = 0;
        refused = 0;
        boolean waiting = false;
        try {
            profiles = job.run();
            error = "";
            waiting = refused > last;
            if (!"delete".equals(what)) prefs().edit().putLong("serverLast", System.currentTimeMillis()).apply();
        } catch (Exception e) {
            Log.w("maOS", "server " + what + ": " + e);
            error = e instanceof HttpError && ((HttpError) e).code == 401 ? "key" : "network";
            sent = 0;
            waiting = playedSince(last);
        }
        busy = false;
        emit(profiles, last > 0 ? sent : 0, waiting && "game".equals(what));   // just linked, everything goes: nothing to confirm
    }

    // The running backup's (the worker's alone): the saves made here that went,
    // and the time of the newest one the server refused.
    private int sent;
    private long refused;

    /** A save made here after that time. */
    private boolean playedSince(long last) {
        File[] profiles = new File(Games.gamesDir(), "saves").listFiles();
        for (File p : profiles == null ? new File[0] : profiles) {
            File[] files = p.listFiles();
            for (File f : files == null ? new File[0] : files) {
                if (f.isFile() && isSave(f.getName()) && f.lastModified() > last && !family.taken.contains(p.getName() + "/" + f.getName())) return true;
            }
        }
        return false;
    }

    /** The profiles linked to a member: profile -> member. */
    private Map<String, String> members() {
        Map<String, String> out = new HashMap<>();
        try {
            JSONArray all = new JSONArray(prefs().getString("serverProfiles", "[]"));
            for (int i = 0; i < all.length(); i++) {
                JSONObject p = all.getJSONObject(i);
                String id = p.optString("id"), member = p.optString("member");
                if (Games.safeName(id) && member.matches("[a-z0-9][a-z0-9-]{0,63}")) out.put(id, member);
            }
        } catch (Exception e) { /* no profile yet */ }
        return out;
    }

    /** The members' saves, in step with the other consoles. One deleted elsewhere
     *  leaves this console's own folder on the server too (kept aside there). */
    private void familySaves() throws Exception {
        for (String path : family.sync(members())) {
            Log.i("maOS", "family: " + path + ": deleted elsewhere, deleted here");
            String[] p = path.split("/");
            call("DELETE", "/v1/saves/" + enc(p[0]) + "/" + enc(p[1]), null, 0);
        }
    }

    /** A game is about to start (off the UI thread): the profile's save is made
     *  the newest, in 2.5 s at most. When two consoles moved on, what to choose
     *  from: {"rom", "from", "versions": [{"id", "console", "here", "current",
     *  "size", "time"}]}; else null. */
    String beforeGame(String profile, String rom) {
        String member = linked() ? members().get(profile) : null;
        if (member == null) return null;
        java.util.concurrent.FutureTask<JSONObject> asked = new java.util.concurrent.FutureTask<>(() -> family.before(profile, member, base(rom)));
        new Thread(asked, "maos-family-save").start();
        try {
            JSONObject save = asked.get(2500, java.util.concurrent.TimeUnit.MILLISECONDS);
            if (save == null) return null;
            JSONObject head = save.getJSONObject("head");
            JSONArray versions = new JSONArray().put(version(head, true));
            for (int i = 0; i < save.getJSONArray("conflicts").length(); i++) {
                versions.put(version(save.getJSONArray("conflicts").getJSONObject(i), false));
            }
            return new JSONObject().put("rom", rom).put("from", head.getString("id")).put("versions", versions).toString();
        } catch (Exception e) {                            // no network: it plays with the save it has
            Log.i("maOS", "family: before the game: " + e);
            return null;
        }
    }

    private JSONObject version(JSONObject v, boolean current) throws Exception {
        return new JSONObject().put("id", v.getString("id")).put("console", v.optString("console"))
                .put("here", v.optString("console").equals(prefs().getString("serverConsole", ""))).put("current", current)
                .put("size", v.getLong("size")).put("time", v.getLong("mtime"));
    }

    /** The version chosen; then told as {"rom", "chosen": true} or {"rom", "error"}. */
    void chooseAsync(String profile, String rom, String version, String from, Listener told) {
        String member = linked() ? members().get(profile) : null;
        new Thread(() -> {
            try {
                JSONObject answer = new JSONObject().put("rom", rom);
                try {
                    if (member == null) throw new java.io.IOException("no member");
                    family.choose(profile, member, base(rom), version, from);
                    answer.put("chosen", true);
                } catch (FamilySaves.Refused e) {          // it moved on meanwhile: asked again as it is now
                    answer.put("chosen", true);
                } catch (Exception e) {
                    Log.w("maOS", "family: choice: " + e);
                    answer.put("error", "network");
                }
                told.onEvent(answer.toString());
            } catch (Exception ignored) { /* nothing to tell */ }
        }, "maos-family-choice").start();
    }

    private static String base(String rom) {
        return rom.contains(".") ? rom.substring(0, rom.lastIndexOf('.')) : rom;
    }

    private JSONArray backup() throws Exception {
        hello();
        Exception failed = null;
        try {
            familySaves();
        } catch (Exception e) {                            // the copy of old still goes
            Log.w("maOS", "server family saves: " + e);
            failed = e;
        }
        Map<String, long[]> gone = new HashMap<>();
        Map<String, long[]> remote = remoteFiles(gone);
        File root = new File(Games.gamesDir(), "saves");
        File[] profiles = root.listFiles();
        if (profiles != null) {
            for (File p : profiles) {
                if (!p.isDirectory() || !Games.safeName(p.getName())) continue;
                File[] files = p.listFiles();
                if (files == null) continue;
                for (File f : files) {
                    if (!f.isFile() || !isSave(f.getName())) continue;
                    String rel = p.getName() + "/" + f.getName();
                    long[] r = remote.get(rel);
                    long[] g = r == null ? gone.get(rel) : null;
                    if (g != null && same(g, f)) {        // deleted in maOS Admin, not played since
                        Log.i("maOS", "server backup: a save deleted there, deleted here: " + f.delete());
                        family.deleted(p.getName(), f.getName());
                        continue;
                    }
                    // Same size, same time (to the second: some file systems round it): already there.
                    if (r != null && same(r, f)) continue;
                    try {
                        put(rel, f);
                        if (!family.taken.contains(rel)) sent++;   // another console's is no news
                    } catch (HttpError e) {               // this one is refused (too big): the others still go
                        if (e.code == 401) throw e;
                        refused = Math.max(refused, f.lastModified());
                        Log.w("maOS", "server backup: " + rel + ": " + e);
                    }
                }
            }
        }
        String json = prefs().getString("serverProfiles", "");
        if (prefs().getBoolean("serverProfilesLook", false)) {
            // Just linked: the players the server knew (a console reset since) are kept
            // for "Récupérer", before this console's own list takes their place there.
            prefs().edit().putString("serverProfilesBefore", new String(call("GET", "/v1/profiles", null, 0), StandardCharsets.UTF_8))
                    .remove("serverProfilesLook").apply();
        }
        if (!json.isEmpty() && !prefs().getBoolean("serverProfilesSent", false)) {
            call("PUT", "/v1/profiles", json.getBytes(StandardCharsets.UTF_8), 0);
            prefs().edit().putBoolean("serverProfilesSent", true).apply();
        }
        Log.i("maOS", "server backup: " + sent + " file(s) sent");
        try {
            syncFamily();
        } catch (Exception e) {                           // never a failed backup for it (an older server: 404)
            Log.w("maOS", "server family: " + e);
        }
        if (failed != null) throw failed;
        return null;
    }

    private JSONArray restore() throws Exception {
        hello();
        Map<String, long[]> remote = remoteFiles(null);
        int got = 0;
        for (Map.Entry<String, long[]> e : remote.entrySet()) {
            String[] parts = e.getKey().split("/");
            if (parts.length != 2 || !Games.safeName(parts[0]) || !Games.safeName(parts[1]) || !isSave(parts[1])) continue;
            File dir = Games.savesDir(parts[0]);
            File f = new File(dir, parts[1]);
            if (f.exists()) continue;                     // the console's own copy wins
            byte[] data = call("GET", "/v1/saves/" + enc(parts[0]) + "/" + enc(parts[1]), null, 0);
            dir.mkdirs();
            File tmp = new File(dir, "." + parts[1] + ".part");
            try (FileOutputStream out = new FileOutputStream(tmp)) {
                out.write(data);
                out.getFD().sync();
            }
            if (!tmp.renameTo(f)) { tmp.delete(); throw new java.io.IOException("cannot write " + f); }
            f.setLastModified(e.getValue()[1]);
            got++;
        }
        Log.i("maOS", "server restore: " + got + " file(s) received");
        JSONArray players = new JSONArray(new String(call("GET", "/v1/profiles", null, 0), StandardCharsets.UTF_8));
        JSONArray before = new JSONArray(prefs().getString("serverProfilesBefore", "[]"));
        for (int i = 0; i < before.length(); i++) players.put(before.get(i));   // the page takes each once
        prefs().edit().remove("serverProfilesBefore").apply();
        return players;
    }

    /** A save file, or the picture of one ("<save>.png"). */
    private static boolean isSave(String name) {
        if (!Games.safeName(name)) return false;
        if (name.endsWith(".png")) name = name.substring(0, name.length() - 4);
        return Games.describe(name) != null;
    }

    private void hello() throws Exception {
        JSONObject o = new JSONObject(new String(call("GET", "/v1/hello", null, 0), StandardCharsets.UTF_8));
        prefs().edit().putString("serverConsole", o.optString("console")).apply();
    }

    private static boolean same(long[] r, File f) {
        return r[0] == f.length() && Math.abs(r[1] - f.lastModified()) < 2000;
    }

    /** "<profile>/<file>" -> {size, mtime}; in gone, those deleted in maOS Admin (server 26+). */
    private Map<String, long[]> remoteFiles(Map<String, long[]> gone) throws Exception {
        JSONObject got = new JSONObject(new String(call("GET", "/v1/saves", null, 0), StandardCharsets.UTF_8));
        Map<String, long[]> out = new HashMap<>();
        list(got.getJSONArray("files"), out);
        if (gone != null && got.has("gone")) list(got.getJSONArray("gone"), gone);
        return out;
    }

    private static void list(JSONArray files, Map<String, long[]> out) throws Exception {
        for (int i = 0; i < files.length(); i++) {
            JSONObject f = files.getJSONObject(i);
            out.put(f.getString("path"), new long[] { f.getLong("size"), f.getLong("mtime") });
        }
    }

    private void put(String rel, File f) throws Exception {
        ByteArrayOutputStream buf = new ByteArrayOutputStream((int) f.length());
        try (InputStream in = new FileInputStream(f)) {
            byte[] b = new byte[16384];
            for (int n; (n = in.read(b)) > 0; ) buf.write(b, 0, n);
        }
        String[] parts = rel.split("/");
        call("PUT", "/v1/saves/" + enc(parts[0]) + "/" + enc(parts[1]), buf.toByteArray(), f.lastModified());
    }

    // ------------------------------------------------------------- Family ----

    static File familyDir() {
        return new File(Games.gamesDir(), "members");
    }

    /** The family as the console has it: {"members", "unlocks", "avatars":
     *  [{"id", "size", "mtime", "file"}]} ("file" in members/avatars/), or {}. */
    String family() {
        File f = new File(familyDir(), "family.json");
        if (!linked() || !f.isFile()) return "{}";
        try (InputStream in = new FileInputStream(f)) {
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            byte[] b = new byte[16384];
            for (int n; (n = in.read(b)) > 0; ) buf.write(b, 0, n);
            return buf.toString("UTF-8");
        } catch (Exception e) {
            return "{}";
        }
    }

    /** Ask the server for the family now (the profile editor opened). */
    void familyAsync() {
        if (!linked()) return;
        worker.execute(() -> {
            try {
                syncFamily();
            } catch (Exception e) {
                Log.w("maOS", "server family: " + e);
            }
        });
    }

    /** A member wears another of their avatars (one unlocked for them), or none (""). */
    void setMemberAvatarAsync(String member, String avatar) {
        if (!linked() || !member.matches("[a-z0-9][a-z0-9-]{0,63}") || !(avatar.isEmpty() || avatar.matches("[a-z0-9][a-z0-9-]{0,63}"))) return;
        worker.execute(() -> {
            try {
                JSONObject body = new JSONObject().put("avatar", avatar.isEmpty() ? JSONObject.NULL : avatar);
                call("POST", "/v1/members/" + member + "/avatar", body.toString().getBytes(StandardCharsets.UTF_8), 0);
                syncFamily();
            } catch (Exception e) {
                Log.w("maOS", "server family: " + e);
                emitFamily();                              // the interface shows what is true again
            }
        });
    }

    /** GET /v1/members; each avatar downloaded when new or changed, the ones
     *  gone deleted. Tells the interface when something changed. */
    private void syncFamily() throws Exception {
        JSONObject got = new JSONObject(new String(call("GET", "/v1/members", null, 0), StandardCharsets.UTF_8));
        File dir = familyDir();
        File pics = new File(dir, "avatars");
        pics.mkdirs();
        JSONObject before;
        try { before = new JSONObject(family()); } catch (Exception e) { before = new JSONObject(); }
        Map<String, JSONObject> had = new HashMap<>();
        JSONArray old = before.optJSONArray("avatars");
        for (int i = 0; old != null && i < old.length(); i++) had.put(old.getJSONObject(i).optString("id"), old.getJSONObject(i));
        JSONArray avatars = got.optJSONArray("avatars");
        JSONArray kept = new JSONArray();
        java.util.Set<String> files = new java.util.HashSet<>();
        for (int i = 0; avatars != null && i < avatars.length(); i++) {
            JSONObject a = avatars.getJSONObject(i);
            String id = a.optString("id");
            if (!id.matches("[a-z0-9][a-z0-9-]{0,63}")) continue;
            JSONObject h = had.get(id);
            String file = h != null ? h.optString("file") : "";
            if (h == null || h.optLong("size") != a.optLong("size") || h.optLong("mtime") != a.optLong("mtime")
                    || file.isEmpty() || !new File(pics, file).isFile()) {
                byte[] data = call("GET", "/v1/avatars/" + id, null, 0);
                String ext = data.length > 3 && (data[0] & 0xff) == 0x89 ? "png" : data.length > 3 && (data[0] & 0xff) == 0xff ? "jpg" : "webp";
                file = id + "-" + a.optLong("mtime") + "." + ext;   // a new name: the interface never shows an old copy
                File tmp = new File(pics, "." + file + ".part");
                try (OutputStream out = new FileOutputStream(tmp)) { out.write(data); }
                if (!tmp.renameTo(new File(pics, file))) { tmp.delete(); throw new java.io.IOException("cannot write " + file); }
            }
            files.add(file);
            kept.put(a.put("file", file));
        }
        got.put("avatars", kept);
        File[] all = pics.listFiles();
        if (all != null) for (File f : all) if (!files.contains(f.getName())) f.delete();
        String json = got.toString();
        if (json.equals(before.toString())) return;
        File tmp = new File(dir, ".family.json.part");
        try (OutputStream out = new FileOutputStream(tmp)) { out.write(json.getBytes(StandardCharsets.UTF_8)); }
        if (!tmp.renameTo(new File(dir, "family.json"))) { tmp.delete(); throw new java.io.IOException("cannot write family.json"); }
        emitFamily();
    }

    private void emitFamily() {
        try {
            listener.onEvent(new JSONObject(state()).put("family", true).toString());
        } catch (Exception ignored) { /* nothing to tell */ }
    }

    private static void deleteTree(File f) {
        File[] inside = f.isDirectory() ? f.listFiles() : null;
        if (inside != null) for (File c : inside) deleteTree(c);
        f.delete();
    }

    private static String enc(String s) throws Exception {
        return URLEncoder.encode(s, "UTF-8").replace("+", "%20");
    }

    private static final class HttpError extends java.io.IOException {
        final int code;
        HttpError(int code) { super("HTTP " + code); this.code = code; }
    }

    private byte[] call(String method, String path, byte[] body, long mtime) throws Exception {
        Map<String, String> headers = new HashMap<>();
        if (mtime > 0) headers.put("X-Mtime", Long.toString(mtime));
        return call(method, path, body, headers);
    }

    private byte[] call(String method, String path, byte[] body, Map<String, String> headers) throws java.io.IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url() + path).openConnection();
        try {
            c.setConnectTimeout(15000);
            c.setReadTimeout(60000);
            c.setRequestMethod(method);
            c.setRequestProperty("Authorization", "Bearer " + key());
            if (!device().isEmpty()) c.setRequestProperty("X-Maos-Device", device());   // which phone (see device())
            for (Map.Entry<String, String> h : headers.entrySet()) c.setRequestProperty(h.getKey(), h.getValue());
            if (body != null) {
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(body.length);
                try (OutputStream out = c.getOutputStream()) {
                    out.write(body);
                }
            }
            int code = c.getResponseCode();
            if (code / 100 != 2) throw new HttpError(code);
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            try (InputStream in = c.getInputStream()) {
                byte[] b = new byte[16384];
                for (int n; (n = in.read(b)) > 0; ) buf.write(b, 0, n);
            }
            return buf.toByteArray();
        } finally {
            c.disconnect();
        }
    }
}
