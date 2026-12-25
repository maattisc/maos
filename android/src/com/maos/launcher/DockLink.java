package com.maos.launcher;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.lang.reflect.Method;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.Base64;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * maOS on the Dock, the console's half of the link (docs/DOCKED.md; the
 * Dock's half is dock/maos-dock.py, whose header lists the messages).
 *
 * Once the Dock is on the console's direct network (Dock), the console
 * connects to it (the Dock never calls the console), both prove they hold the
 * key shared at pairing, and the console gives the Dock its interface. Then
 * it answers the Dock's calls: only the console's own methods of the bridge
 * (docs/BRIDGE.md, kind "console", read from the APK's bridge.json), with its
 * own key put in the key's place; it gives the files the page asks for, from
 * its few folders of pictures only; and it sends the Dock its events
 * (MainActivity.emit), the controller's included.
 *
 * Plain Java and org.json, no Android: tested on a PC against the Dock's
 * shell (tools/ci/DockLinkTest.java). The Android side is a Host.
 */
final class DockLink {

    /** What the link needs from maOS. */
    interface Host {
        /** The Bridge object, whose methods are called by name. */
        Object bridge();
        /** maOS's own key (the page's window.maosKey). */
        String key();
        /** docs/BRIDGE.md as dock/bridge.json. */
        String bridgeList() throws IOException;
        /** The interface the console runs, as a zip, and its version. */
        byte[] uiZip() throws IOException;
        String uiVersion();
        /** The Dock's shell this console carries (dock/ in its APK), as a flat
         *  zip, and its version (maos-dock.py's VERSION); null: none. */
        byte[] dockShellZip() throws IOException;
        String dockShellVersion();
        /** A file of the console's under one of FILES, or null. */
        byte[] file(String path) throws IOException;
        /** A game on the TV (docs/DOCKED.md, "Games on the Dock"): one of its
         *  files, kind "rom", "srm", "state" (the profile's saves) or "core"
         *  (the pinned core for the Dock, as its zip); null: none. */
        java.io.File gameFile(String kind, String core, String rom, String profile) throws IOException;
        /** The pinned core's SHA-256 for the Dock (its zip). */
        String dockCoreSha(String core);
        /** A save the Dock's game wrote: the console's own, from now on. */
        boolean putSave(String kind, String core, String rom, String profile, byte[] data) throws IOException;
        /** A file of an app carried in its package (apps/<id>/web/<path>), or null; its type. */
        java.io.File appFile(String id, String path) throws IOException;
        String appType(String path);
        /** Which buttons the Dock wants: "", "menu" or "game" (Bridge.setAppPad). */
        void pad(String mode);
        /** The link is up, or gone. */
        void linked(boolean on);
        void log(String what);
    }

    static final int PORT = 8472;
    static final int VERSION = 1;
    /** The controller's events: to the Dock only while linked (MainActivity.emit). */
    static final Set<String> BUTTONS = new HashSet<>(Arrays.asList("maosPad", "maosAppPad", "maosAppAxes", "maosBack"));
    /** The only folders the Dock may read: pictures the page shows. */
    static final String[] FILES = { "art/", "server-art/", "apps/", "members/avatars/", "old-art/" };

    private final Host host;
    private final byte[] key;
    int port = PORT;                             // another one for tests only (DockLinkProbe)
    private final ExecutorService calls = Executors.newFixedThreadPool(3);
    private final Object sending = new Object();   // one message at a time on the link
    // The events, in their order: they come from Android's main thread (the
    // controller's buttons), where it refuses any use of the network.
    private final ExecutorService outbox = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "maos-dock-events");
        t.setDaemon(true);
        return t;
    });
    private volatile Socket socket;
    private volatile OutputStream out;
    private volatile boolean linked;
    private volatile String dockAt;              // the address being tried, or linked
    private volatile String shellSent;           // the Dock's shell given once already: never twice
    private Set<String> console, events;         // the console's methods; events worth sending

    DockLink(Host host, byte[] key) {
        this.host = host;
        this.key = key;
    }

    boolean linked() {
        return linked;
    }

    /** The Dock is on the network at this address: link to it (once). */
    synchronized void dockAt(final String address) {
        if (address == null || address.equals(dockAt)) return;
        close();
        dockAt = address;
        Thread t = new Thread(() -> run(address), "maos-dock-link");
        t.setDaemon(true);
        t.start();
    }

    /** The Dock left, or the network went down. */
    synchronized void gone() {
        dockAt = null;
        close();
    }

    private void close() {
        Socket s = socket;
        socket = null;
        if (s != null) try { s.close(); } catch (IOException ignored) { /* gone already */ }
    }

    // -------------------------------------------------------------- link ----

    private void run(String address) {
        Socket s = new Socket();
        try {
            loadList();
            s.connect(new InetSocketAddress(address, port), 4000);
            s.setSoTimeout(5000);
            s.setTcpNoDelay(true);
            socket = s;
            out = s.getOutputStream();
            BufferedReader in = new BufferedReader(new InputStreamReader(s.getInputStream(), StandardCharsets.UTF_8));
            JSONObject hello = new JSONObject(in.readLine());
            String n1 = hello.getString("nonce");
            // The Dock's shell older than the one this console carries: the console updates it first.
            String ours = host.dockShellVersion();
            boolean update = ours != null && newer(ours, hello.optString("shell", "0")) && !ours.equals(shellSent);
            if (!update && hello.optInt("v") != VERSION) throw new IOException("the Dock speaks link " + hello.optInt("v"));
            String n2 = nonce();
            JSONObject mine = new JSONObject().put("t", "hello").put("v", VERSION).put("nonce", n2)
                    .put("proof", proof("console", n1, n2));
            if (update) mine.put("update", true);
            send(mine);
            String line = in.readLine();
            JSONObject ok = new JSONObject(line == null ? "{}" : line);
            if (!"ok".equals(ok.optString("t"))) throw new IOException("refused: " + ok.optString("why", "the key"));
            if (!same(ok.optString("proof"), proof("dock", n1, n2))) throw new IOException("the Dock did not prove the key");
            if (update) {
                byte[] zip = host.dockShellZip();
                s.setSoTimeout(30000);
                send(new JSONObject().put("t", "shell").put("version", ours)
                        .put("zip", Base64.getEncoder().encodeToString(zip)).put("sha256", sha256(zip)));
                shellSent = ours;
                String done = in.readLine();
                JSONObject a = new JSONObject(done == null ? "{}" : done);
                if (!"updated".equals(a.optString("t"))) throw new IOException("the Dock kept its shell: " + a.optString("why", "no answer"));
                host.log("dock link: the Dock's shell " + hello.optString("shell", "?") + " -> " + ours + ", it starts again");
                return;                        // the next sight of the Dock links to the new one
            }
            s.setSoTimeout(0);
            s.setKeepAlive(true);
            send(new JSONObject().put("t", "ui").put("version", host.uiVersion())
                    .put("zip", Base64.getEncoder().encodeToString(host.uiZip())));
            linked = true;
            host.log("dock link: up (" + address + ")");
            host.linked(true);
            for (String l; (l = in.readLine()) != null; ) take(new JSONObject(l));
        } catch (Exception e) {
            host.log("dock link: " + e);
        } finally {
            boolean was = linked;
            linked = false;
            try { s.close(); } catch (IOException ignored) { /* closed */ }
            synchronized (this) {
                if (socket == s) socket = null;
                if (address.equals(dockAt)) dockAt = null;   // the next sight of the Dock tries again
            }
            if (was) {
                host.log("dock link: down");
                host.linked(false);
            }
        }
    }

    private void take(final JSONObject msg) {
        switch (msg.optString("t")) {
            case "call":
                calls.execute(() -> answer(msg.optInt("id"), call(msg.optString("method"), msg.optJSONArray("args"))));
                break;
            case "file":
                calls.execute(() -> file(msg.optInt("id"), msg.optString("path")));
                break;
            case "pad":
                host.pad(msg.optString("mode"));
                break;
            case "read":
                calls.execute(() -> read(msg));
                break;
            case "put":
                calls.execute(() -> put(msg));
                break;
            default:
                break;
        }
    }

    /** One of the console's bridge methods, by name; anything else: null. */
    Object call(String method, JSONArray args) {
        if (console == null || !console.contains(method)) {
            host.log("dock link: not the console's to answer: " + method);
            return null;
        }
        int n = args == null ? 0 : args.length();
        for (Method m : host.bridge().getClass().getMethods()) {
            if (!m.getName().equals(method) || m.getParameterTypes().length != n) continue;
            try {
                Class<?>[] types = m.getParameterTypes();
                Object[] values = new Object[n];
                for (int i = 0; i < n; i++) values[i] = value(types[i], args.isNull(i) ? null : args.get(i));
                if (n > 0 && keyed.contains(method)) values[0] = host.key();   // the console's own key
                m.setAccessible(true);                  // the Bridge class is maOS's own, not public
                return m.invoke(host.bridge(), values);
            } catch (Exception e) {
                host.log("dock link: " + method + ": " + e);
                return null;
            }
        }
        return null;
    }

    private static Object value(Class<?> type, Object v) {
        if (type == String.class) return v == null ? null : String.valueOf(v);
        if (type == int.class) return v instanceof Number ? ((Number) v).intValue() : 0;
        if (type == float.class) return v instanceof Number ? ((Number) v).floatValue() : 0f;
        if (type == boolean.class) return Boolean.TRUE.equals(v);
        return v;
    }

    private void answer(int id, Object value) {
        try {
            send(new JSONObject().put("t", "answer").put("id", id).put("value", value == null ? JSONObject.NULL : value));
        } catch (Exception e) {
            host.log("dock link: answer " + e);
        }
    }

    private void file(int id, String path) {
        JSONObject a = new JSONObject();
        try {
            a.put("t", "answer").put("id", id).put("data", JSONObject.NULL);
            if (allowed(path)) {
                byte[] b = host.file(path);
                if (b != null) a.put("data", Base64.getEncoder().encodeToString(b)).put("type", type(path));
            }
            send(a);
        } catch (Exception e) {
            host.log("dock link: file " + e);
        }
    }

    static final int CHUNK = 1 << 20;            // what the Dock asks at most at a time

    /** A game's name, its core's, a profile's: Games.safeName. */
    static boolean safe(String s) {
        return s != null && s.matches("[A-Za-z0-9_.()\\[\\] -]+") && !s.contains("..") && !s.startsWith(".");
    }

    private void read(JSONObject msg) {
        JSONObject a = new JSONObject();
        try {
            a.put("t", "answer").put("id", msg.optInt("id")).put("data", JSONObject.NULL);
            String kind = msg.optString("kind"), core = msg.optString("core"), rom = msg.optString("rom"), profile = msg.optString("profile");
            java.io.File f = null;
            if (Arrays.asList("rom", "srm", "state", "core").contains(kind) && safe(core) && safe(rom) && safe(profile)) {
                f = host.gameFile(kind, core, rom, profile);
            } else if ("app".equals(kind) && appId(msg.optString("app")) && appPath(msg.optString("path"))) {
                f = host.appFile(msg.optString("app"), msg.optString("path"));
                if (f != null) a.put("type", host.appType(msg.optString("path")));
            }
            if (f != null && f.isFile()) {
                long size = f.length(), offset = Math.max(0, msg.optLong("offset"));
                int length = (int) Math.max(0, Math.min(Math.min(msg.optInt("length", CHUNK), CHUNK), size - offset));
                byte[] b = new byte[length];
                try (java.io.RandomAccessFile in = new java.io.RandomAccessFile(f, "r")) {
                    in.seek(offset);
                    in.readFully(b);
                }
                a.put("data", Base64.getEncoder().encodeToString(b)).put("size", size);
                if ("core".equals(kind)) a.put("sha256", host.dockCoreSha(core));
            }
            send(a);
        } catch (Exception e) {
            host.log("dock link: read " + e);
            try { send(a.put("data", JSONObject.NULL).put("error", true)); } catch (Exception ignored) { /* the link is gone */ }   // not "none"
        }
    }

    /** An app's id, and a file of its web/ folder (AppPackages.validId, validPath). */
    static boolean appId(String id) {
        return id != null && id.matches("[a-z0-9-]{1,64}");
    }

    static boolean appPath(String path) {
        if (path == null || path.isEmpty() || path.length() > 1024) return false;
        for (String part : path.split("/", -1)) {
            if (part.isEmpty() || part.startsWith(".") || part.length() > 255) return false;
            for (char c : part.toCharArray()) if (c < 0x20 || c == 0x7f || c == '\\' || c == ':') return false;
        }
        return true;
    }

    private void put(JSONObject msg) {
        boolean ok = false;
        try {
            String kind = msg.optString("kind"), core = msg.optString("core"), rom = msg.optString("rom"), profile = msg.optString("profile");
            if (("srm".equals(kind) || "state".equals(kind)) && safe(core) && safe(rom) && safe(profile)) {
                ok = host.putSave(kind, core, rom, profile, Base64.getDecoder().decode(msg.optString("data")));
            }
        } catch (Exception e) {
            host.log("dock link: put " + e);
        }
        answer(msg.optInt("id"), ok);
    }

    static boolean allowed(String path) {
        if (path == null || path.isEmpty() || path.contains("..") || path.contains("\\") || path.startsWith("/")) return false;
        for (String f : FILES) if (path.startsWith(f) && path.length() > f.length()) return true;
        return false;
    }

    private static String type(String path) {
        String p = path.toLowerCase(java.util.Locale.ROOT);
        if (p.endsWith(".png")) return "image/png";
        if (p.endsWith(".jpg") || p.endsWith(".jpeg")) return "image/jpeg";
        if (p.endsWith(".webp")) return "image/webp";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".gif")) return "image/gif";
        return "application/octet-stream";
    }

    private final java.util.Map<Object, JSONObject> axes = new java.util.concurrent.ConcurrentHashMap<>();   // per player

    /** One of maOS's events (MainActivity.emit): only the console's and the controller's go. */
    void event(String name, Object... args) {
        if (!linked || events == null || !events.contains(name)) return;
        final OutputStream to = out;         // this link only: never late, on the next one
        final JSONObject msg;
        try {
            JSONArray a = new JSONArray();
            for (Object o : args) a.put(o == null ? JSONObject.NULL : o);
            msg = new JSONObject().put("t", "event").put("name", name).put("args", a);
        } catch (Exception e) {
            host.log("dock link: event " + e);
            return;
        }
        // Sticks say a lot: only where they are now waits to go, never a queue of it.
        final boolean moving = "maosAppAxes".equals(name);
        if (moving && axes.put(args[0], msg) != null) return;
        outbox.execute(() -> {
            JSONObject now = moving ? axes.remove(args[0]) : msg;
            if (now == null || !linked || out != to) return;
            try {
                send(now);
            } catch (IOException e) {
                host.log("dock link: event " + e);
            }
        });
    }

    private void send(JSONObject msg) throws IOException {
        OutputStream o = out;
        if (o == null) throw new IOException("no link");
        byte[] b = (msg.toString() + "\n").getBytes(StandardCharsets.UTF_8);
        synchronized (sending) { o.write(b); o.flush(); }
    }

    // ----------------------------------------------------------- helpers ----

    private final Set<String> keyed = new HashSet<>();

    private synchronized void loadList() throws Exception {
        if (console != null) return;
        JSONObject list = new JSONObject(host.bridgeList());
        JSONObject m = list.getJSONObject("methods");
        Set<String> c = new HashSet<>();
        for (java.util.Iterator<String> it = m.keys(); it.hasNext(); ) {
            String name = it.next();
            JSONObject info = m.getJSONObject(name);
            if ("console".equals(info.optString("kind"))) c.add(name);
            if (info.optBoolean("key")) keyed.add(name);
        }
        JSONObject e = list.getJSONObject("events");
        Set<String> ev = new HashSet<>();
        for (java.util.Iterator<String> it = e.keys(); it.hasNext(); ) {
            String name = it.next();
            String kind = e.getString(name);
            if ("console".equals(kind) || "buttons".equals(kind)) ev.add(name);
        }
        events = ev;
        console = c;
    }

    private String proof(String who, String n1, String n2) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(key, "HmacSHA256"));
        byte[] h = mac.doFinal((who + " " + n1 + " " + n2).getBytes(StandardCharsets.UTF_8));
        StringBuilder hex = new StringBuilder();
        for (byte b : h) hex.append(String.format("%02x", b));
        return hex.toString();
    }

    /** "0.2.0" newer than "0.1.9"; anything unreadable counts as 0. */
    static boolean newer(String a, String b) {
        String[] x = a.split("\\."), y = b.split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            int p = i < x.length ? num(x[i]) : 0, q = i < y.length ? num(y[i]) : 0;
            if (p != q) return p > q;
        }
        return false;
    }

    private static int num(String s) {
        try { return Integer.parseInt(s.replaceAll("[^0-9].*$", "")); } catch (NumberFormatException e) { return 0; }
    }

    private static String sha256(byte[] b) throws Exception {
        StringBuilder hex = new StringBuilder();
        for (byte x : java.security.MessageDigest.getInstance("SHA-256").digest(b)) hex.append(String.format("%02x", x));
        return hex.toString();
    }

    private static boolean same(String a, String b) {
        return java.security.MessageDigest.isEqual(a.getBytes(StandardCharsets.UTF_8), b.getBytes(StandardCharsets.UTF_8));
    }

    private static String nonce() {
        byte[] b = new byte[16];
        new SecureRandom().nextBytes(b);
        StringBuilder hex = new StringBuilder();
        for (byte x : b) hex.append(String.format("%02x", x));
        return hex.toString();
    }

    /** "KEY=" of dock.cfg: hex, 16 bytes at least; null otherwise. */
    static byte[] parseKey(String hex) {
        if (hex == null || !hex.matches("([0-9a-fA-F]{2}){16,64}")) return null;
        byte[] b = new byte[hex.length() / 2];
        for (int i = 0; i < b.length; i++) b[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16);
        return b;
    }
}
