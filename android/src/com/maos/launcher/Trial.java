package com.maos.launcher;

/** Which interface is watched while it starts (MainActivity, Updater "Trial"):
 *  the one on the screen, not one installed meanwhile and waiting for
 *  "Redémarrer". (Tested on the JVM: tools/ci/java, TrialTest.) */
final class Trial {
    private boolean shown;                  // the page on the screen is the version on trial

    /** The page is loaded (again) from what is installed now. */
    void loaded(boolean onTrial) { shown = onTrial; }

    /** Whether it must say it started, else the previous one is back. */
    boolean watched(boolean onTrial) { return shown && onTrial; }

    /** The page says it started: true, the version on trial is kept. */
    boolean started(boolean onTrial) {
        boolean kept = watched(onTrial);
        shown = false;
        return kept;
    }
}
