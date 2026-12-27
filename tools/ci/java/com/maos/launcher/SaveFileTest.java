package com.maos.launcher;

import java.io.File;
import java.nio.file.Files;
import java.util.Arrays;

/** A save that cannot be read is never taken for none, nor written over (SaveFile.java). */
public final class SaveFileTest {
    private static int failed;

    private static void check(boolean ok, String what) {
        if (!ok) failed++;
        System.out.println((ok ? "ok   " : "FAIL ") + what);
    }

    private static boolean refused(File f) {
        try { SaveFile.read(f); return false; } catch (SaveFile.Unreadable e) { return true; }
    }

    public static void main(String[] args) throws Exception {
        File dir = Files.createTempDirectory("maos-save").toFile();
        File f = new File(dir, "x.srm");
        check(SaveFile.read(f) == null, "a game never played has none");
        SaveFile.write(f, new byte[] {1, 2, 3});
        check(Arrays.equals(SaveFile.read(f), new byte[] {1, 2, 3}), "written, read");
        check(dir.list().length == 1, "nothing else left");
        // A folder in its place reads as a damaged file does: there, and an error (root reads all the rest).
        File bad = new File(dir, "bad.srm");
        check(bad.mkdir() && refused(bad), "there and not readable: refused, not \"none\"");
        boolean kept = false;
        try { SaveFile.write(bad, new byte[] {9}); } catch (java.io.IOException e) { kept = bad.isDirectory(); }
        check(kept, "what cannot be replaced stays, and it is said");
        if (failed > 0) System.exit(1);
    }
}
