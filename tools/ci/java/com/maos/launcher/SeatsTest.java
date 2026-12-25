package com.maos.launcher;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** The console's players (Seats.java) against tools/ci/seats.tsv, the Dock's too (dock-players-test.py). */
public final class SeatsTest {
    public static void main(String[] args) throws Exception {
        Seats seats = new Seats();
        int checked = 0, failed = 0;
        for (String line : Files.readAllLines(Paths.get(args[0]))) {
            if (line.trim().isEmpty()) { seats = new Seats(); continue; }
            if (line.startsWith("#")) continue;
            String[] f = line.split("\t");
            seats.settle(list(f[1]), f[0].equals("1"), f.length > 3 ? f[3] : null);
            List<String> want = list(f[2]);
            for (int i = 0; i < want.size(); i++) {
                checked++;
                int at = seats.of(want.get(i));
                if (at != (i < 4 ? i : -1)) { failed++; System.out.println("FAIL " + line + ": " + want.get(i) + " sits at " + at); }
            }
            if (seats.of("nobody") != -1) { failed++; System.out.println("FAIL nobody has a seat"); }
        }
        System.out.println("seats: " + checked + " checks, " + failed + " failures");
        if (failed > 0 || checked == 0) System.exit(1);
    }

    private static List<String> list(String s) {
        return s.equals("-") ? new ArrayList<>() : new ArrayList<>(Arrays.asList(s.split(",")));
    }
}
