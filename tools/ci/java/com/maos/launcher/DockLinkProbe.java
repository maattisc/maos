package com.maos.launcher;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.FileWriter;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.HashMap;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * DockLinkProbe: the console's half of the link (android DockLink.java), run
 * on a PC against the Dock's shell (dock/maos-dock.py), with the same
 * made-up console as tools/ci/dock-fake-console.py: two profiles in its
 * storage, no game, no server. Test data only. Built and run by
 * tools/ci/dock-test.mjs --console java:
 *
 *   javac -cp json.jar -d out android/src/com/maos/launcher/DockLink.java tools/ci/java/com/maos/launcher/DockLinkProbe.java
 *   java -cp out:json.jar com.maos.launcher.DockLinkProbe <key file> <host> <port> <log file>
 *
 * Each bridge call the console gets is written to the log, one JSON object
 * per line ({"t": "call", "method", "args"}, the key as the console sees it);
 * a line on standard input, "<event name> <JSON list>", is sent as maOS's
 * event (MainActivity.emit).
 */
public final class DockLinkProbe {
    static final String KEY = "console-own-key";
    static FileWriter log;

    /** A made-up console's bridge: the methods the interface asks at start. */
    public static final class FakeBridge {
        final Map<String, String> storage = new HashMap<>();
        FakeBridge() {
            storage.put("maos.profiles", "[{\"id\":\"p-lola\",\"name\":\"Lola\",\"color\":\"pink\"},"
                    + "{\"id\":\"p-tom\",\"name\":\"Tom\",\"color\":\"green\"},"
                    + "{\"id\":\"admin\",\"name\":\"Admin\",\"color\":\"purple\",\"admin\":true}]");
            storage.put("maos.profile", "\"p-lola\"");
        }
        static void got(String method, Object... args) {
            try {
                JSONArray a = new JSONArray();
                for (Object o : args) a.put(o == null ? JSONObject.NULL : o);
                synchronized (DockLinkProbe.class) {
                    log.write(new JSONObject().put("t", "call").put("method", method).put("args", a) + "\n");
                    log.flush();
                }
            } catch (IOException e) { throw new RuntimeException(e); }
        }
        public String getStorage(String key) {
            got("getStorage", key);
            return KEY.equals(key) ? new JSONObject(storage).toString() : "{}";
        }
        public boolean setStorage(String key, String name, String value) {
            got("setStorage", key, name, value);
            if (!KEY.equals(key)) return false;
            if (value == null) storage.remove(name); else storage.put(name, value);
            return true;
        }
        public String getBattery() { got("getBattery"); return "{\"level\": 64, \"charging\": false}"; }
        public int getWifiLevel() { got("getWifiLevel"); return 0; }
        public String getConfig() { got("getConfig"); return ""; }
        public String getUpdateStatus() { got("getUpdateStatus"); return "{}"; }
        public String getFamily(String key) { got("getFamily", key); return "{}"; }
        public String getRootState() { got("getRootState"); return "ok"; }
        public boolean isRooted() { got("isRooted"); return true; }
        public String listPads() { got("listPads"); return "[{\"id\":\"g8\",\"name\":\"Manette\",\"own\":true}]"; }
        public String listGames() { got("listGames"); return "[]"; }
        // PROBE_GAMES/apps/<id>/app.json: the console's apps carried in their package.
        public String listApps() {
            got("listApps");
            JSONArray out = new JSONArray();
            String games = System.getenv("PROBE_GAMES");
            java.io.File[] apps = games == null ? null : new java.io.File(games, "apps").listFiles();
            if (apps != null) for (java.io.File d : apps) {
                try {
                    out.put(new JSONObject(new String(Files.readAllBytes(d.toPath().resolve("app.json")), StandardCharsets.UTF_8)).put("files", new JSONArray()));
                } catch (Exception ignored) { /* not an app */ }
            }
            return out.toString();
        }
        public void setServerProfiles(String key, String json) { got("setServerProfiles", key, json); }
        // Not the console's (kind "hand"): the Dock must never get it called.
        public boolean power(String key, String what) { got("power", key, what); return true; }
    }

    public static void main(String[] a) throws Exception {
        byte[] key = DockLink.parseKey(new String(Files.readAllBytes(Paths.get(a[0])), StandardCharsets.UTF_8).trim());
        log = new FileWriter(a[3], true);
        final FakeBridge bridge = new FakeBridge();
        final Path root = Paths.get("").toAbsolutePath();
        final Object done = new Object();
        final DockLink[] selfLink = new DockLink[1];
        DockLink link = new DockLink(new DockLink.Host() {
            public Object bridge() { return bridge; }
            public String key() { return KEY; }
            public String bridgeList() throws IOException { return new String(Files.readAllBytes(root.resolve("dock/bridge.json")), StandardCharsets.UTF_8); }
            public byte[] uiZip() throws IOException {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                try (ZipOutputStream z = new ZipOutputStream(out); java.util.stream.Stream<Path> files = Files.walk(root.resolve("ui"))) {
                    for (Path f : (Iterable<Path>) files.filter(Files::isRegularFile).sorted()::iterator) {
                        z.putNextEntry(new ZipEntry("ui/" + root.resolve("ui").relativize(f).toString().replace('\\', '/')));
                        z.write(Files.readAllBytes(f));
                        z.closeEntry();
                    }
                }
                return out.toByteArray();
            }
            public String uiVersion() { return "probe"; }
            // The Dock's shell of this repository, as the APK carries it (assets/dock).
            public byte[] dockShellZip() throws IOException {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                try (ZipOutputStream z = new ZipOutputStream(out); java.util.stream.Stream<Path> files = Files.list(root.resolve("dock"))) {
                    for (Path f : (Iterable<Path>) files.filter(p -> p.getFileName().toString().matches("[a-z0-9][a-z0-9.-]*\\.(py|js|json|service)")).sorted()::iterator) {
                        z.putNextEntry(new ZipEntry(f.getFileName().toString()));
                        z.write(Files.readAllBytes(f));
                        z.closeEntry();
                    }
                }
                return out.toByteArray();
            }
            public String dockShellVersion() {
                try {
                    java.util.regex.Matcher m = java.util.regex.Pattern.compile("(?m)^VERSION = \"([0-9.]+)\"")
                            .matcher(new String(Files.readAllBytes(root.resolve("dock/maos-dock.py")), StandardCharsets.UTF_8));
                    return m.find() ? m.group(1) : null;
                } catch (IOException e) { return null; }
            }
            public byte[] file(String path) { return null; }
            // A game on the TV: PROBE_GAMES holds roms/, saves/<profile>/ and the Dock's core zips.
            public java.io.File gameFile(String kind, String core, String rom, String profile) {
                String games = System.getenv("PROBE_GAMES");
                if (games == null) return null;
                String base = rom.contains(".") ? rom.substring(0, rom.lastIndexOf('.')) : rom;
                switch (kind) {
                    case "rom": return new java.io.File(games, "roms/" + rom);
                    case "srm": case "state": return new java.io.File(games, "saves/" + profile + "/" + base + "." + kind);
                    case "core": return new java.io.File(games, pin(core, "file"));
                    default: return null;
                }
            }
            public String dockCoreSha(String core) { return pin(core, "sha256"); }
            public java.io.File appFile(String id, String path) throws IOException {
                java.io.File web = new java.io.File(System.getenv("PROBE_GAMES"), "apps/" + id + "/web");
                java.io.File f = new java.io.File(web, path);
                return f.isFile() && f.getCanonicalPath().startsWith(web.getCanonicalPath() + java.io.File.separator) ? f : null;
            }
            public String appType(String path) {
                return path.endsWith(".html") ? "text/html" : path.endsWith(".js") ? "text/javascript" : "application/octet-stream";
            }
            String pin(String core, String what) {
                try {
                    return new JSONObject(new String(Files.readAllBytes(root.resolve("tools/cores/cores.json")), StandardCharsets.UTF_8))
                            .getJSONObject("cores").getJSONObject(core).getJSONObject("files").getJSONObject("x86_64-linux").getString(what);
                } catch (Exception e) { return "none"; }
            }
            public boolean putSave(String kind, String core, String rom, String profile, byte[] data) throws IOException {
                FakeBridge.got("putSave", kind, rom, profile, data.length);
                String base = rom.contains(".") ? rom.substring(0, rom.lastIndexOf('.')) : rom;
                Path dir = Paths.get(System.getenv("PROBE_GAMES"), "saves", profile);
                Files.createDirectories(dir);
                Files.write(dir.resolve(base + "." + kind), data);
                return true;
            }
            public void pad(String mode) { FakeBridge.got("pad", mode); }
            public void linked(boolean on) {
                System.out.println(on ? "linked" : "unlinked");
                System.out.flush();
                // The Dock may only ever reach the console's own methods: never power (kind "hand").
                if (on) System.out.println("power from the link: " + selfLink[0].call("power", new JSONArray().put("").put("off")));
            }
            public void log(String what) { System.out.println(what); }
        }, key);
        selfLink[0] = link;
        link.port = Integer.parseInt(a[2]);
        // As Dock.check does: the Dock seen again every few seconds, linked when it is not.
        Thread seen = new Thread(() -> {
            while (true) {
                link.dockAt(a[1]);
                try { Thread.sleep(1500); } catch (InterruptedException e) { return; }
            }
        });
        seen.setDaemon(true);
        seen.start();
        Thread events = new Thread(() -> {
            try (BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8))) {
                for (String l; (l = in.readLine()) != null; ) {
                    l = l.trim();
                    int sp = l.indexOf(' ');
                    String name = sp < 0 ? l : l.substring(0, sp);
                    JSONArray args = new JSONArray(sp < 0 ? "[]" : l.substring(sp + 1));
                    Object[] o = new Object[args.length()];
                    for (int i = 0; i < o.length; i++) o[i] = args.get(i);
                    if (!name.isEmpty()) link.event(name, o);
                }
            } catch (IOException ignored) { /* stdin closed */ }
        });
        events.setDaemon(true);
        events.start();
        synchronized (done) { done.wait(); }
    }
}
