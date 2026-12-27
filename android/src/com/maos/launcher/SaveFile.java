package com.maos.launcher;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** A game's save on the console. One that is there and cannot be read is not
 *  "none": the game would start from nothing, then write over it. (Tested on
 *  the JVM: tools/ci/java, SaveFileTest; the Kubb's: dock/saves.py.) */
final class SaveFile {
    private SaveFile() { }

    /** There, and not readable: the game must not start. */
    static final class Unreadable extends IOException {
        Unreadable(File f, String why) { super(f.getName() + ": " + why); }
    }

    /** Its bytes, whole; null: there is none (an empty file holds nothing). */
    static byte[] read(File f) throws Unreadable {
        if (!f.exists() || f.isFile() && f.length() == 0) return null;
        try (InputStream in = new FileInputStream(f)) {
            byte[] b = new byte[(int) f.length()];
            for (int n = 0, r; n < b.length; n += r) {
                r = in.read(b, n, b.length - n);
                if (r < 0) throw new IOException("cut short");
            }
            return b;
        } catch (IOException e) {
            throw new Unreadable(f, String.valueOf(e.getMessage()));
        }
    }

    /** Whole, or the one before stays. */
    static void write(File f, byte[] b) throws IOException {
        File tmp = new File(f.getPath() + ".part");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(b);
            out.getFD().sync();                     // on the disk before it takes the last one's place
        } catch (IOException e) {
            tmp.delete();
            throw e;
        }
        if (!tmp.renameTo(f)) throw new IOException("rename");
    }
}
