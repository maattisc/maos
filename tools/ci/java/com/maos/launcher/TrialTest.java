package com.maos.launcher;

/** An interface update: the one that does not start goes back, a good one never does (Trial.java). */
public final class TrialTest {
    private static int failed;

    private static void check(boolean ok, String what) {
        if (!ok) failed++;
        System.out.println((ok ? "ok   " : "FAIL ") + what);
    }

    public static void main(String[] args) {
        Trial t = new Trial();
        t.loaded(false);
        check(!t.watched(false), "nothing new: nothing watched");
        // Installed while the old page runs; the screen goes off, then on.
        check(!t.watched(true), "a new version waits for Redemarrer: not watched, whatever the screen does");
        check(!t.started(true), "the old page cannot say the new one started");
        t.loaded(true);                      // Redemarrer
        check(t.watched(true), "loaded: watched");
        check(t.watched(true), "the screen off and on: still watched");
        check(t.started(true), "it started: kept");
        check(!t.watched(true), "then another one is installed: not watched");
        t.loaded(true);
        check(t.watched(true), "the one that does not start: watched until it goes back");
        t.loaded(false);
        check(!t.watched(false), "back to the previous one");
        if (failed > 0) System.exit(1);
    }
}
