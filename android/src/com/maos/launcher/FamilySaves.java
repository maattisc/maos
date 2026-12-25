package com.maos.launcher;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.BooleanSupplier;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * A member's saves, the same on every console (server 30+, its "Family
 * saves"; docs/PLAN-DEUX-CONSOLES.md, step 3). Each profile linked to a
 * member keeps its files where they always were (saves/<profile>/); this
 * keeps them and the server's in step:
 *  - what was played here is sent, with the version it was made from;
 *  - what another console made is taken, never over something not sent, nor
 *    over the save of the game being played;
 *  - two consoles that both moved on: each keeps its own until the family
 *    chooses (before() gives the choice, at the game's start).
 * Save states stay with their console. No network: the game plays with the
 * save it has, sent later.
 *
 * What is known of each file (the version it is, its content's mark) is in
 * saves/.family.json. Lost, nothing is: the server says "same", or keeps both.
 *
 * Nothing of Android here: run against the real server by
 * tools/ci/family-test.py.
 */
final class FamilySaves {

    /** The console's calls to its server. */
    interface Server {
        byte[] call(String method, String path, byte[] body, Map<String, String> headers) throws IOException;
    }

    /** The server's answer is no. */
    static final class Refused extends IOException {
        final int code;
        Refused(int code) { super("HTTP " + code); this.code = code; }
    }

    /** A game file's system, as the server names them (server/maos-server.py, PLATFORMS). */
    static final Map<String, String> SYSTEMS = new HashMap<>();
    static {
        for (String s : ("nes=nes gb=gb gbc=gbc gba=gba sfc=snes smc=snes md=md gen=md bin=md sms=sms gg=gg nds=nds "
                + "rvz=gc iso=gc").split(" ")) SYSTEMS.put(s.substring(0, s.indexOf('=')), s.substring(s.indexOf('=') + 1));
    }

    /** "<profile>/<game>" being played on the console: its save is the game's. */
    static volatile String playing;

    private final File saves;
    private final File[] roms;
    private final Server server;
    private final BooleanSupplier mayTake;
    private final ReentrantLock turn = new ReentrantLock();
    private JSONObject known;

    /** mayTake: false while something else may be using the saves (a game on the TV). */
    FamilySaves(File home, File oldHome, Server server, BooleanSupplier mayTake) {
        this.saves = new File(home, "saves");
        this.roms = new File[] { new File(home, "roms"), new File(oldHome, "roms") };
        this.server = server;
        this.mayTake = mayTake;
    }

    // -------------------------------------------------------- From outside ----

    /** Every save of the linked profiles (profile -> member), sent and taken.
     *  Returns those deleted here because they were elsewhere ("<profile>/<file>"). */
    List<String> sync(Map<String, String> members) throws Exception {
        List<String> removed = new ArrayList<>();
        if (members.isEmpty()) return removed;
        turn.lock();
        try {
            JSONArray there = list();
            if (there == null) return removed;             // a server from before
            Map<String, String> systems = systems();
            boolean changed = false;
            for (Map.Entry<String, String> m : members.entrySet()) {
                File[] files = new File(saves, m.getKey()).listFiles();
                for (File f : files == null ? new File[0] : files) {
                    if (isSave(f.getName())) changed |= send(m.getKey(), m.getValue(), f.getName(), systems);
                }
                changed |= sendDeleted(m.getKey(), m.getValue());
            }
            if (changed) there = list();
            for (int i = 0; there != null && i < there.length(); i++) {
                JSONObject item = there.getJSONObject(i);
                for (Map.Entry<String, String> m : members.entrySet()) {
                    if (m.getValue().equals(item.getString("member")) && take(m.getKey(), item, systems)) {
                        removed.add(m.getKey() + "/" + item.getString("file"));
                    }
                }
            }
            return removed;
        } finally {
            turn.unlock();
        }
    }

    /** A game is about to start: its save is made the newest. When two consoles
     *  moved on, nothing is taken and the save is returned, with its "conflicts". */
    JSONObject before(String profile, String member, String game) throws Exception {
        if (!turn.tryLock(2, TimeUnit.SECONDS)) return null;
        try {
            Map<String, String> systems = systems();
            String file = game + ".srm";
            if (!systems.containsKey(game)) return null;
            if (new File(saves, profile + "/" + file).isFile()) send(profile, member, file, systems);
            JSONArray there = list();
            for (int i = 0; there != null && i < there.length(); i++) {
                JSONObject item = there.getJSONObject(i);
                if (!item.getString("member").equals(member) || !item.getString("file").equals(file)
                        || !item.getString("system").equals(systems.get(game))) continue;
                if (item.getJSONArray("conflicts").length() > 0) return item;
                take(profile, item, systems);
            }
            return null;
        } finally {
            turn.unlock();
        }
    }

    /** The family chose: that version is the one, here and everywhere. */
    void choose(String profile, String member, String game, String version, String from) throws Exception {
        String system = systems().get(game);
        if (system == null) throw new IOException("no such game");
        JSONObject body = new JSONObject().put("version", version).put("from", from);
        server.call("POST", path(member, system, game + ".srm"), body.toString().getBytes(StandardCharsets.UTF_8), new HashMap<>());
    }

    /** A save deleted by hand: for the member too, at the next sync. */
    synchronized void deleted(String profile, String file) {
        JSONObject e = known().optJSONObject(profile + "/" + file);
        if (e == null) return;
        try {
            keep(profile + "/" + file, e.put("deleted", true));
        } catch (Exception ex) { /* it comes back at the next sync */ }
    }

    // ------------------------------------------------------------- One save ----

    /** What was played here, to the server. */
    private boolean send(String profile, String member, String file, Map<String, String> systems) throws Exception {
        String system = systems.get(game(file));
        if (system == null) return false;                  // a game no longer here: its save stays as it is
        String path = profile + "/" + file;
        File f = new File(saves, path);
        long time = f.lastModified();
        byte[] data = Files.readAllBytes(f.toPath());
        JSONObject e = entry(path, member, system);
        String mark = mark(data);
        if (data.length == 0 || (e != null && mark.equals(e.getString("sha")))) return false;
        Map<String, String> h = new HashMap<>();
        h.put("X-Mtime", Long.toString(Math.max(0, time)));
        if (e != null) h.put("X-Version", e.getString("version"));
        JSONObject got;
        try {
            got = new JSONObject(new String(server.call("PUT", path(member, system, file), data, h), StandardCharsets.UTF_8));
        } catch (Refused r) {
            if (r.code == 401) throw r;
            return false;                                  // this one is refused (too big, no such member): the others still go
        }
        keep(path, new JSONObject().put("member", member).put("system", system)
                .put("version", got.getString("version")).put("sha", mark));
        return true;
    }

    /** Those deleted here by hand. */
    private boolean sendDeleted(String profile, String member) throws Exception {
        List<String> owed = new ArrayList<>();
        synchronized (this) {
            for (Iterator<String> it = known().keys(); it.hasNext(); ) {
                String path = it.next();
                JSONObject e = known().getJSONObject(path);
                if (path.startsWith(profile + "/") && e.optBoolean("deleted") && member.equals(e.getString("member"))) owed.add(path);
            }
        }
        for (String path : owed) {
            JSONObject e = known().getJSONObject(path);
            Map<String, String> h = new HashMap<>();
            h.put("X-Version", e.getString("version"));
            try {
                server.call("DELETE", path(member, e.getString("system"), path.substring(profile.length() + 1)), null, h);
            } catch (Refused r) {
                if (r.code == 401) throw r;
                e.remove("deleted");                       // played elsewhere since: it stays, and comes back here
                keep(path, e);
                continue;
            }
            synchronized (this) {
                File f = new File(saves, path);
                if (f.isFile() && mark(f).equals(e.getString("sha"))) f.delete();
                keep(path, null);
            }
        }
        return !owed.isEmpty();
    }

    /** The server's, here, if nothing here would be lost. True when it was deleted elsewhere, so here. */
    private boolean take(String profile, JSONObject item, Map<String, String> systems) throws Exception {
        String member = item.getString("member"), system = item.getString("system"), file = item.getString("file");
        if (!isSave(file) || !SAFE.matcher(file).matches() || !system.equals(systems.get(game(file)))) return false;   // a game not here
        String path = profile + "/" + file;
        File f = new File(saves, path);
        JSONObject e = entry(path, member, system);
        String here = f.isFile() ? mark(f) : null;
        if (!untouched(e, here)) return false;
        JSONObject want = item.optJSONObject("head");
        JSONArray waiting = item.getJSONArray("conflicts");
        for (int i = 0; e != null && i < waiting.length(); i++) {
            if (!waiting.getJSONObject(i).getString("id").equals(e.getString("version"))) continue;
            if (here != null) return false;                // this console's own waits for the choice
            want = waiting.getJSONObject(i);
        }
        if (want == null) {                                // deleted for the member
            if (e == null) return false;
            synchronized (this) {
                if (!free(path) || !untouched(e, f.isFile() ? mark(f) : null)) return false;
                boolean was = f.delete();
                keep(path, null);
                return was;
            }
        }
        String id = want.getString("id"), sha = want.getString("sha");
        if (e != null && here != null && id.equals(e.getString("version"))) return false;
        byte[] data = null;
        if (!sha.equals(here)) {
            data = server.call("GET", path(member, system, file) + "/" + enc(id), null, new HashMap<>());
            if (!mark(data).equals(sha)) throw new IOException(path + ": not the save expected");
        }
        synchronized (this) {
            // Looked at again: a game may have started, or written, meanwhile.
            JSONObject now = entry(path, member, system);
            if (!free(path) || !untouched(now, f.isFile() ? mark(f) : null)) return false;
            if (data != null) {
                write(f, data);
                f.setLastModified(want.getLong("mtime"));
            }
            keep(path, new JSONObject().put("member", member).put("system", system).put("version", id).put("sha", sha));
        }
        return false;
    }

    /** Nothing here that the server does not have. */
    private static boolean untouched(JSONObject e, String here) throws Exception {
        if (e == null) return here == null;
        return !e.optBoolean("deleted") && (here == null || here.equals(e.getString("sha")));
    }

    private boolean free(String path) {
        return mayTake.getAsBoolean() && !(game(path)).equals(playing);
    }

    // --------------------------------------------------------------- Pieces ----

    /** The family's saves; null: a server that has none (before 30). */
    private JSONArray list() throws Exception {
        try {
            return new JSONObject(new String(server.call("GET", "/v1/family/saves", null, new HashMap<>()), StandardCharsets.UTF_8))
                    .getJSONArray("saves");
        } catch (Refused r) {
            if (r.code == 404) return null;
            throw r;
        }
    }

    private static String path(String member, String system, String file) throws IOException {
        return "/v1/family/saves/" + enc(member) + "/" + enc(system) + "/" + enc(file);
    }

    private static String enc(String s) throws IOException {
        return java.net.URLEncoder.encode(s, "UTF-8").replace("+", "%20");
    }

    // The rule of Games.safeName: a name from the server stays in its folder.
    private static final java.util.regex.Pattern SAFE = java.util.regex.Pattern.compile("(?!\\.)(?!.*\\.\\.)[A-Za-z0-9_.()\\[\\] -]+");

    private static boolean isSave(String name) {
        return !name.startsWith(".") && (name.endsWith(".srm") || name.endsWith(".sav")) && name.length() > 4;
    }

    private static String game(String file) {
        return file.substring(0, file.lastIndexOf('.'));
    }

    /** The games on this console: name without extension -> system. */
    private Map<String, String> systems() {
        Map<String, String> out = new HashMap<>();
        for (File dir : roms) {
            String[] names = dir.list();
            for (String n : names == null ? new String[0] : names) {
                int dot = n.lastIndexOf('.');
                String system = dot < 1 ? null : SYSTEMS.get(n.substring(dot + 1).toLowerCase(Locale.ROOT));
                if (system != null) out.putIfAbsent(n.substring(0, dot), system);
            }
        }
        return out;
    }

    static String mark(byte[] data) throws IOException {
        try {
            StringBuilder b = new StringBuilder();
            for (byte x : MessageDigest.getInstance("SHA-256").digest(data)) b.append(String.format("%02x", x));
            return b.toString();
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IOException(e);
        }
    }

    private static String mark(File f) throws IOException {
        return mark(Files.readAllBytes(f.toPath()));
    }

    private static void write(File f, byte[] data) throws IOException {
        f.getParentFile().mkdirs();
        File tmp = new File(f.getParentFile(), "." + f.getName() + ".part");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(data);
            out.getFD().sync();
        }
        if (!tmp.renameTo(f)) { tmp.delete(); throw new IOException("cannot write " + f); }
    }

    // ---------------------------------------------------- What is known of them ----

    private synchronized JSONObject known() {
        if (known == null) {
            try {
                known = new JSONObject(new String(Files.readAllBytes(new File(saves, ".family.json").toPath()), StandardCharsets.UTF_8));
            } catch (Exception e) {
                known = new JSONObject();
            }
        }
        return known;
    }

    /** What is known of a file, if it was this member's on this system. */
    private synchronized JSONObject entry(String path, String member, String system) {
        JSONObject e = known().optJSONObject(path);
        return e != null && member.equals(e.optString("member")) && system.equals(e.optString("system")) ? e : null;
    }

    private synchronized void keep(String path, JSONObject e) throws Exception {
        if (e == null) known().remove(path); else known().put(path, e);
        write(new File(saves, ".family.json"), known().toString().getBytes(StandardCharsets.UTF_8));
    }
}
