package com.maos.launcher;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** The portable console's interface, replaced and put back (UiFiles.java), with real files. */
public final class UiFilesTest {
    private static int failed;
    private static File dir, zip;
    private static UiFiles ui;

    private static void check(boolean ok, String what) {
        if (!ok) failed++;
        System.out.println((ok ? "ok   " : "FAIL ") + what);
    }

    /** An update: its files, each holding its version. */
    private static File update(String version, String... names) throws IOException {
        try (ZipOutputStream z = new ZipOutputStream(new FileOutputStream(zip))) {
            for (String n : names) {
                z.putNextEntry(new ZipEntry(n));
                z.write(version.getBytes(StandardCharsets.UTF_8));
            }
        }
        return zip;
    }

    private static String install(String version, String... names) {
        try {
            ui.install(update(version, names));
            return "ok";
        } catch (IOException e) {
            return "refused";
        }
    }

    private static String in(String path) throws IOException {
        File f = new File(dir, path);
        return f.exists() ? new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8) : "";
    }

    public static void main(String[] args) throws IOException {
        File work = Files.createTempDirectory("maos-ui-").toFile();
        dir = new File(work, "files");
        dir.mkdir();
        zip = new File(work, "u.zip");
        ui = new UiFiles(dir);
        String[] whole = { "index.html", "version.json", "js/main.js" };

        check(!ui.onTrial() && !ui.putOnTrial(), "a new console: the APK's own interface, nothing on trial");
        check(install("1", whole).equals("ok") && in("ui/js/main.js").equals("1") && ui.onTrial(), "a first update: in place, on trial");
        ui.rollBack();
        check(!new File(dir, "ui").exists(), "it does not start: the APK's own again");

        install("1", whole);
        ui.confirm();
        check(!ui.onTrial(), "it starts: kept");
        install("2", "index.html", "version.json");
        check(in("ui/index.html").equals("2") && in("ui/js/main.js").isEmpty() && in("ui_prev/index.html").equals("1"),
                "the next one: nothing left of the one before in it, which is kept aside");
        ui.rollBack();
        check(in("ui/index.html").equals("1") && !ui.onTrial() && !new File(dir, "ui_prev").exists(), "it does not start: the one before is back, not on trial");

        check(install("3", "index.html").equals("refused") && in("ui/index.html").equals("1"), "one without its version: refused, nothing changed");
        check(install("3", "index.html", "version.json", "../out.js").equals("refused") && in("ui/index.html").equals("1")
                && !new File(dir, "out.js").exists(), "one that writes elsewhere: refused, nothing written there");
        Files.write(update("3", whole).toPath(), new byte[] { 1, 2, 3 });
        try {
            ui.install(zip);
            check(false, "a damaged file: refused");
        } catch (IOException e) {
            check(in("ui/index.html").equals("1") && !new File(dir, "ui_new").exists(), "a damaged file: refused, nothing left of it");
        }
        // The power cut in the middle of the swap: the one in use put aside, the new one not there yet.
        new File(dir, "ui").renameTo(new File(dir, "ui_old"));
        new File(dir, "ui_new").mkdir();
        check(install("4", whole).equals("ok") && in("ui/index.html").equals("4") && !new File(dir, "ui_old").exists()
                && !new File(dir, "ui_new").exists(), "after a power cut in the middle: the next update goes in");

        check(ui.putOnTrial() || ui.onTrial(), "put on trial again by hand");
        check(UiFiles.compare("0.9.126", "0.9.99") > 0 && UiFiles.compare("1.0", "1.0.0") == 0 && UiFiles.compare("0.9.9", "0.10.0") < 0,
                "versions compared by number");
        if (failed > 0) System.exit(1);
    }
}
