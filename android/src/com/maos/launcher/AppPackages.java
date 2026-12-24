package com.maos.launcher;

import android.net.Uri;
import android.util.Log;
import android.webkit.WebResourceResponse;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * App packages (docs/PACKAGES.md): one file, "<id>.mapp", made on the PC by
 * tools/pack-app.ps1, for a custom app of this console:
 *
 *   app.json     {"format": 1, "id", "name", "url" or "start", "pad", "colors": [a, b], "icon"}
 *   icon.svg / icon.png   the drawing in the middle of its tile (optional)
 *   cover.png    a picture covering its tile (optional)
 *   web/...      the app itself, when it is carried in the package ("start":
 *                its first page in web/, e.g. "index.html")
 *
 * An app is either an address ("url", a web app like the home server's) or
 * carried in its package ("start"): maOS then serves its files itself, at
 * https://<id>.apps.maos.invalid/ (serve(), from the WebView), without Wi-Fi
 * and without anything of it online. That address is its own origin, apart
 * from maOS's page (file://): the app cannot reach maOS's key.
 *
 * A package copied into maOS's apps folder (files/apps, by cable, a pack or
 * the family's server) is opened the next time maOS lists its apps: it
 * becomes the folder apps/<id>/ (the same files), then the package file is
 * deleted. A newer package of the same app replaces it whole.
 */
final class AppPackages {

    static final String EXTENSION = ".mapp";
    /** Where an app carried in its package is served: https://<id>.apps.maos.invalid/
     *  (.invalid never exists on the network: every request is answered here). */
    static final String HOST = ".apps.maos.invalid";
    private static final String[] FILES = { "app.json", "icon.svg", "icon.png", "cover.png" };
    private static final String WEB = "web/";
    private static final long MAX_ENTRY = 8L * 1024 * 1024;        // an app package holds a few pictures
    private static final long MAX_WEB_FILE = 64L * 1024 * 1024;    // a game's sprite sheets, its music
    private static final long MAX_WEB = 512L * 1024 * 1024;        // the whole app
    private static final int MAX_WEB_FILES = 10000;
    private static final String UNPACKING = ".unpacking";          // not an id: never listed

    private AppPackages() { }

    private static File dir() {
        return new File(Games.gamesDir(), "apps");
    }

    /** Every packaged app, as JSON: [{...app.json, "files": ["icon.png", ...]}].
     *  Packages waiting are opened first. */
    static synchronized String list() {
        Packs.unpackAll();                 // a pack's apps first
        unpackAll();
        JSONArray out = new JSONArray();
        File[] dirs = dir().listFiles();
        if (dirs == null) return out.toString();
        for (File d : dirs) {
            File json = new File(d, "app.json");
            if (!d.isDirectory() || !json.isFile()) continue;
            try (InputStream in = new FileInputStream(json)) {
                JSONObject app = new JSONObject(new String(read(in, MAX_ENTRY), "UTF-8"));
                if (!d.getName().equals(app.optString("id"))) continue;
                JSONArray files = new JSONArray();
                for (String f : FILES) if (!f.equals("app.json") && new File(d, f).isFile()) files.put(f);
                out.put(app.put("files", files));
            } catch (Exception e) {
                Log.w("maOS", "app " + d.getName() + ": " + e);
            }
        }
        return out.toString();
    }

    /** Remove a packaged app (uninstall from the Bibliothèque). */
    static synchronized boolean delete(String id) {
        if (!validId(id)) return false;
        File d = new File(dir(), id);
        return d.isDirectory() && deleteTree(d);
    }

    private static boolean validId(String id) {
        return id != null && id.matches("[a-z0-9-]{1,64}");
    }

    /** A file of the app's web/ folder, as written in the package and asked
     *  by its pages: names apart by "/", none empty or starting with a dot
     *  (no "..", no hidden files), no "\" or ":". */
    static boolean validPath(String path) {
        if (path == null || path.isEmpty() || path.length() > 1024) return false;
        for (String part : path.split("/", -1)) {
            if (part.isEmpty() || part.startsWith(".") || part.length() > 255) return false;
            for (int i = 0; i < part.length(); i++) {
                char c = part.charAt(i);
                if (c < 0x20 || c == 0x7f || c == '\\' || c == ':') return false;
            }
        }
        return true;
    }

    private static boolean deleteTree(File f) {
        File[] inside = f.isDirectory() ? f.listFiles() : null;
        if (inside != null) for (File c : inside) deleteTree(c);
        return f.delete();
    }

    private static void unpackAll() {
        File[] files = dir().listFiles();
        if (files == null) return;
        for (File f : files) {
            if (!f.isFile() || !f.getName().toLowerCase(Locale.ROOT).endsWith(EXTENSION)) continue;
            try {
                unpack(f);
                if (!f.delete()) Log.w("maOS", "package: could not delete " + f.getName());
                Log.i("maOS", "package: " + f.getName() + " opened");
            } catch (Exception e) {
                Log.w("maOS", "package: " + f.getName() + ": " + e);   // left there: copy a good one over it
            } finally {
                deleteTree(new File(dir(), UNPACKING));
            }
        }
    }

    // Into apps/.unpacking first (app.json may come after the app's files in
    // the zip), then, once it is a good package, in place of the old app.
    private static void unpack(File pkg) throws Exception {
        File tmp = new File(dir(), UNPACKING);
        deleteTree(tmp);
        if (!tmp.mkdirs()) throw new IOException("cannot create " + tmp);
        File web = new File(tmp, "web");
        String webRoot = web.getCanonicalPath() + File.separator;
        long total = 0;
        int count = 0;
        try (ZipInputStream zip = new ZipInputStream(new FileInputStream(pkg))) {
            ZipEntry e;
            while ((e = zip.getNextEntry()) != null) {
                String name = e.getName();
                if (e.isDirectory()) continue;
                if (name.startsWith(WEB)) {
                    String rel = name.substring(WEB.length());
                    if (!validPath(rel)) { Log.w("maOS", "package: skipped " + name); continue; }
                    if (++count > MAX_WEB_FILES) throw new IOException("too many files");
                    File to = new File(web, rel);
                    if (!to.getCanonicalPath().startsWith(webRoot)) throw new IOException("bad path: " + name);
                    File parent = to.getParentFile();
                    if (parent != null && !parent.isDirectory() && !parent.mkdirs()) throw new IOException("cannot create " + parent);
                    total += copy(zip, to, Math.min(MAX_WEB_FILE, MAX_WEB - total));
                    continue;
                }
                for (String f : FILES) {
                    if (f.equals(name)) {
                        try (OutputStream out = new FileOutputStream(new File(tmp, f))) {
                            out.write(read(zip, MAX_ENTRY));
                        }
                    }
                }
            }
        }
        File json = new File(tmp, "app.json");
        if (!json.isFile()) throw new IOException("app.json missing");
        JSONObject app;
        try (InputStream in = new FileInputStream(json)) {
            app = new JSONObject(new String(read(in, MAX_ENTRY), "UTF-8"));
        }
        String id = app.optString("id");
        if (!validId(id)) throw new IOException("bad id: " + id);
        String start = app.optString("start");
        if (!start.isEmpty()) {
            if (!validPath(start) || !new File(web, start).isFile()) throw new IOException("start page missing: " + start);
        } else {
            if (!app.optString("url").matches("https?://.+")) throw new IOException("bad url");
            deleteTree(web);                                // an address: nothing of it is served
        }
        File d = new File(dir(), id);
        if (d.exists() && !deleteTree(d)) throw new IOException("cannot replace " + d);   // a newer package replaces the app whole
        if (!tmp.renameTo(d)) throw new IOException("cannot create " + d);
    }

    /**
     * The WebView asks for a file of an app carried in its package
     * (https://<id>.apps.maos.invalid/<path>): the file, from apps/<id>/web/,
     * or "not found". null for any other address (left to the WebView).
     */
    static WebResourceResponse serve(Uri url, String method) {
        String host = url.getHost();
        if (host == null || !host.toLowerCase(Locale.ROOT).endsWith(HOST)) return null;
        String id = host.substring(0, host.length() - HOST.length()).toLowerCase(Locale.ROOT);
        if (!"https".equals(url.getScheme()) || !validId(id) || !("GET".equals(method) || "HEAD".equals(method))) return missing();
        String path = url.getPath();                     // decoded: %20 is a space
        if (path == null || path.isEmpty()) path = "/";
        if (path.endsWith("/")) path += "index.html";
        String rel = path.substring(1);
        try {
            File f = webFile(id, rel);
            if (f == null) return missing();
            String type = mime(rel);
            boolean text = type.startsWith("text/") || type.endsWith("javascript") || type.endsWith("json") || type.endsWith("xml");
            return new WebResourceResponse(type, text ? "UTF-8" : null, 200, "OK", headers(),
                    "HEAD".equals(method) ? new ByteArrayInputStream(new byte[0]) : new FileInputStream(f));
        } catch (IOException e) {
            return missing();
        }
    }

    /** A file of an app carried in its package (apps/<id>/web/<rel>), or null:
     *  for the WebView here, and for the Dock (DockLink, "read" of kind "app"). */
    static File webFile(String id, String rel) throws IOException {
        if (!validId(id) || !validPath(rel)) return null;
        File web = new File(new File(dir(), id), "web");
        File f = new File(web, rel);
        return f.isFile() && f.getCanonicalPath().startsWith(web.getCanonicalPath() + File.separator) ? f : null;
    }

    private static WebResourceResponse missing() {
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found", headers(), new ByteArrayInputStream(new byte[0]));
    }

    private static Map<String, String> headers() {
        Map<String, String> h = new HashMap<>();
        h.put("Cache-Control", "no-cache");              // a newer package shows at once
        h.put("X-Content-Type-Options", "nosniff");
        return h;
    }

    private static final Map<String, String> TYPES = new HashMap<>();
    static {
        String[] t = {
            "html", "text/html", "htm", "text/html", "css", "text/css", "txt", "text/plain", "csv", "text/csv",
            "js", "text/javascript", "mjs", "text/javascript", "json", "application/json", "map", "application/json",
            "xml", "application/xml", "wasm", "application/wasm",
            "png", "image/png", "jpg", "image/jpeg", "jpeg", "image/jpeg", "gif", "image/gif", "webp", "image/webp",
            "avif", "image/avif", "svg", "image/svg+xml", "ico", "image/x-icon", "bmp", "image/bmp",
            "mp3", "audio/mpeg", "ogg", "audio/ogg", "oga", "audio/ogg", "opus", "audio/ogg", "wav", "audio/wav",
            "m4a", "audio/mp4", "flac", "audio/flac", "mid", "audio/midi", "midi", "audio/midi",
            "mp4", "video/mp4", "webm", "video/webm",
            "woff", "font/woff", "woff2", "font/woff2", "ttf", "font/ttf", "otf", "font/otf",
        };
        for (int i = 0; i < t.length; i += 2) TYPES.put(t[i], t[i + 1]);
    }

    static String mime(String path) {
        int dot = path.lastIndexOf('.');
        String type = dot < 0 ? null : TYPES.get(path.substring(dot + 1).toLowerCase(Locale.ROOT));
        return type != null ? type : "application/octet-stream";
    }

    private static long copy(InputStream in, File to, long limit) throws IOException {
        long n = 0;
        byte[] buf = new byte[65536];
        try (OutputStream out = new FileOutputStream(to)) {
            for (int r; (r = in.read(buf)) > 0; ) {
                n += r;
                if (n > limit) throw new IOException(to.getName() + ": too big");
                out.write(buf, 0, r);
            }
        }
        return n;
    }

    private static byte[] read(InputStream in, long limit) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        for (int n; (n = in.read(buf)) > 0; ) {
            out.write(buf, 0, n);
            if (out.size() > limit) throw new IOException("entry too big");
        }
        return out.toByteArray();
    }
}
