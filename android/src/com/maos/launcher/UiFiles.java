package com.maos.launcher;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** The interface's files in maOS's private storage (Updater): ui, the one in
 *  use; ui_prev, the one before, to go back to; ui_new and ui_old only during
 *  the swap. Without ui, the one in the APK is used.
 *  (Tested on the JVM: tools/ci/java, UiFilesTest.) */
final class UiFiles {
    static final String TRIAL = ".trial";      // in ui: it has not proved it starts

    private final File files, current, prev;

    UiFiles(File files) {
        this.files = files;
        current = new File(files, "ui");
        prev = new File(files, "ui_prev");
    }

    /** The new version in the place of the old one, on trial. If it fails, the old one is still there. */
    void install(File zip) throws IOException {
        File fresh = new File(files, "ui_new");
        File old = new File(files, "ui_old");
        delete(fresh);
        try {
            unzip(zip, fresh);
            if (!new File(fresh, "index.html").exists() || !new File(fresh, "version.json").exists())
                throw new IOException("archive invalide : index.html ou version.json manquant");
            if (!new File(fresh, TRIAL).createNewFile()) throw new IOException("impossible d'installer la nouvelle version");
        } catch (IOException e) {
            delete(fresh);
            throw e;
        }
        delete(old);
        if (current.exists() && !current.renameTo(old)) throw new IOException("impossible de remplacer l'ancienne version");
        if (!fresh.renameTo(current)) {
            old.renameTo(current);
            throw new IOException("impossible d'installer la nouvelle version");
        }
        delete(prev);
        if (old.exists() && !old.renameTo(prev)) delete(old);
    }

    boolean onTrial() {
        return new File(current, TRIAL).exists();
    }

    boolean putOnTrial() {
        try {
            return current.isDirectory() && new File(current, TRIAL).createNewFile();
        } catch (IOException e) {
            return false;
        }
    }

    /** It started: kept. */
    void confirm() {
        new File(current, TRIAL).delete();
    }

    /** It did not start: the one before is back, else the APK's own. */
    void rollBack() {
        delete(current);
        if (prev.exists() && !prev.renameTo(current)) delete(prev);
    }

    private static void unzip(File zip, File dest) throws IOException {
        String root = dest.getCanonicalPath() + File.separator;
        try (ZipInputStream in = new ZipInputStream(new FileInputStream(zip))) {
            ZipEntry e;
            while ((e = in.getNextEntry()) != null) {
                File f = new File(dest, e.getName());
                if (!f.getCanonicalPath().startsWith(root)) throw new IOException("chemin interdit dans l'archive");
                if (e.isDirectory()) {
                    f.mkdirs();
                } else {
                    f.getParentFile().mkdirs();
                    try (OutputStream out = new FileOutputStream(f)) {
                        copy(in, out);
                    }
                }
            }
        }
    }

    static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
    }

    private static void delete(File f) {
        File[] children = f.listFiles();
        if (children != null) for (File c : children) delete(c);
        f.delete();
    }

    /** Compare "1.2.10" with "1.3.0": negative, zero or positive. */
    static int compare(String a, String b) {
        String[] x = a.split("\\.");
        String[] y = b.split("\\.");
        for (int i = 0; i < Math.max(x.length, y.length); i++) {
            int p = i < x.length ? number(x[i]) : 0;
            int q = i < y.length ? number(y[i]) : 0;
            if (p != q) return Integer.compare(p, q);
        }
        return 0;
    }

    private static int number(String s) {
        try {
            return Integer.parseInt(s.replaceAll("[^0-9]", ""));
        } catch (NumberFormatException e) {
            return 0;
        }
    }
}
