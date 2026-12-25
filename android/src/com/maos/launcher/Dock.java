package com.maos.launcher;

import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The whole console on the TV, with no network at all (docs/DOCK.md, "The
 * whole console on the TV"). Neither the router nor the Internet. Only when
 * asked, in Diffusion ("Diffuser", join()): maOS makes a Wi-Fi network for the
 * Dock alone; the Dock, which looks for it, joins it (tools/dock/console-on-tv.py).
 *
 * The network is always 2.4 GHz (the Pi 3B has nothing else): on the
 * router's channel when the console is on a 2.4 GHz router (one radio, no
 * hopping), channel 6 otherwise. It stays while the Dock is on it, and goes at
 * screen off, or when the Dock has been gone for a few seconds (no TV any
 * more: the Dock leaves it).
 *
 * The Dock never calls the console (that would wake it in standby): only the
 * console acts. Set up by /data/adb/maos/dock.cfg (root only: SSID=, PASS=);
 * without it, or without root, nothing happens.
 */
final class Dock {

    private static final String CFG = "/data/adb/maos/dock.cfg";
    // The script this class replaces: both at once would fight over the network.
    private static final String OLD = "/data/adb/service.d/maos-dock.sh";
    private static final String LOCK = "maos-dock";

    private static final long TICK_MS = 3000;
    private static final long JOIN_MS = 45000;    // the Dock looks every 4 s, but may miss it at first
    private static final long GONE_MS = 10000;    // the Dock left (no TV any more)
    private static final int CHANNEL_6 = 2437;

    private final Handler handler = new Handler(Looper.getMainLooper());
    // Root commands one after the other: a quick off then on always ends on.
    private final ExecutorService one = Executors.newSingleThreadExecutor();

    private volatile String ssid, pass;     // null: no Dock set up
    private volatile DockLink link;         // maOS on the Dock (KEY= in dock.cfg), or null
    private final java.util.function.Function<byte[], DockLink> makeLink;
    private volatile boolean screen;        // the screen is on
    private volatile boolean ap;            // the network is up, or on its way
    private volatile long apSince, dockSeen;
    private volatile boolean checking;
    private volatile boolean wanted;        // "Diffuser" was pressed, and the Dock not left since

    /** makeLink: the link to the Dock's shell, for the key of dock.cfg (KEY=). */
    Dock(java.util.function.Function<byte[], DockLink> makeLink) {
        this.makeLink = makeLink;
        one.execute(this::load);
    }

    /** Screen on (also at maOS's start, the screen being on). */
    void screenOn() {
        handler.post(() -> {
            if (screen) return;
            screen = true;
            handler.removeCallbacks(tick);
            handler.post(tick);
        });
    }

    /** Screen off: no network; but maOS on the Dock goes on (the
     *  console's screen may sleep while the TV shows maOS). */
    void screenOff() {
        handler.post(() -> {
            screen = false;
            if (docked() || joining()) return;
            wanted = false;
            handler.removeCallbacks(tick);
            if (ap) one.execute(this::stopAp);
        });
    }

    /** maOS on the Dock is in use (DockLink). */
    boolean docked() {
        DockLink l = link;
        return l != null && l.linked();
    }

    /** On its way to maOS on the Dock: the lock screen, left alone, turns the
     *  screen off after 10 s, before the link is there. It then goes on, for
     *  JOIN_MS at most. */
    private boolean joining() {
        return link != null && ap && wanted && SystemClock.elapsedRealtime() - apSince < JOIN_MS;
    }

    /** The Dock, for the Diffusion page (Bridge.getDockState): "" none set
     *  up, "on" maOS is on it, "looking" on its way there, else "held". */
    String state() {
        if (link == null) return "";
        return docked() ? "on" : wanted ? "looking" : "held";
    }

    /** Diffusion, "Diffuser" (Bridge.joinDock): the only way to the Dock. */
    void join() {
        handler.post(() -> {
            if (ssid == null || !screen) return;
            wanted = true;
            start();
        });
    }

    /** The network, unless the one before is still going down (the next tick then). */
    private void start() {
        if (ap) return;
        ap = true;
        one.execute(this::startAp);
    }

    /** "Arrêter" (Bridge.leaveDock): the console leaves the Dock. */
    void leave() {
        wanted = false;
        handler.post(() -> {
            if (ap) one.execute(this::stopAp);
        });
    }

    void close() {
        screen = false;
        handler.removeCallbacks(tick);
        if (ap) one.execute(this::stopAp);
        one.shutdown();
    }

    // ---------------------------------------------------------------- setup

    private void load() {
        String out = SystemSetup.Root.run("dock config",
                "[ -e " + OLD + " ] && echo OLD=1", "cat " + CFG + " 2>/dev/null", "true");
        if (out == null) return;                      // no root
        String s = null, p = null, k = null;
        boolean old = false;
        for (String line : out.split("\n")) {
            line = line.trim();
            if (line.startsWith("SSID=")) s = line.substring(5);
            else if (line.startsWith("PASS=")) p = line.substring(5);
            else if (line.startsWith("KEY=")) k = line.substring(4);
            else if (line.equals("OLD=1")) old = true;
        }
        if (old) { Log.i("maOS", "dock: maos-dock.sh is still there, left to it"); return; }
        if (s == null || p == null || !safe(s) || !safe(p) || p.length() < 8) return;
        pass = p;
        ssid = s;
        byte[] key = DockLink.parseKey(k);
        if (key != null) link = makeLink.apply(key);   // maOS on the Dock; without it, the picture (scrcpy)
        Log.i("maOS", "dock: set up" + (key != null ? ", with maOS on the Dock" : ""));
        // Never leave a network from an earlier run of maOS.
        stopAp();
        handler.post(tick);
    }

    /** Goes into a root command as is. */
    private static boolean safe(String v) {
        return v.matches("[A-Za-z0-9._-]{1,32}");
    }

    // ----------------------------------------------------------------- loop

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            if (ssid == null) return;
            if (!screen && !docked() && !joining()) {          // the console left the Dock, screen off
                wanted = false;
                if (ap) one.execute(Dock.this::stopAp);
                return;
            }
            if (!wanted) {
                if (ap) one.execute(Dock.this::stopAp);
            } else if (ap) {
                if (!checking) { checking = true; one.execute(Dock.this::check); }
            } else if (screen) {
                start();
            }
            handler.postDelayed(this, TICK_MS);
        }
    };

    // -------------------------------------------------------------- network

    private static final String AP_IF =
            "I=$(iw dev | grep -B8 'type AP' | sed -n 's/.*Interface //p' | tail -1)";

    private void startAp() {
        if (!screen || !wanted) { ap = false; return; }
        apSince = SystemClock.elapsedRealtime();
        dockSeen = 0;
        String out = SystemSetup.Root.run("dock network on",
                // The router's channel if it is 2.4 GHz, channel 6 otherwise.
                "F=$(iw dev wlan0 link 2>/dev/null | sed -n 's/.*freq: \\([0-9]*\\).*/\\1/p')",
                "[ -n \"$F\" ] && [ \"$F\" -lt 3000 ] || F=" + CHANNEL_6,
                // The processor must stay up to take the network down after the screen.
                "echo " + LOCK + " > /sys/power/wake_lock",
                "cmd wifi force-hi-perf-mode enabled",
                "up() { cmd wifi start-softap '" + ssid + "' wpa2 '" + pass + "' -b 2 -f $F >/dev/null; }",
                "up",
                // Asked just as the network before goes down (maOS started again,
                // an update), Android drops the request: asked once more.
                "for t in 1 2 3 4 5 6 7 8 9; do sleep 1; " + AP_IF + "; [ -n \"$I\" ] && break; [ $t = 4 ] && up; done",
                "[ -n \"$I\" ] || { echo none; exit 0; }",
                "sleep 1",
                // The channel Android really chose (iw does not show it for an AP here).
                "A=$(dumpsys wifi 2>/dev/null | sed -n 's/.*SoftApInfo{.*frequency= *\\([0-9]*\\).*/\\1/p' | head -1)",
                // Lost packets sent again after 30 ms, not 200: they froze the picture.
                "N=$(ip route show table main dev \"$I\" | sed -n 's/^\\([0-9./]*\\) .*/\\1/p' | head -1)",
                "[ -n \"$N\" ] && for t in \"$I\" \"${I}_local\" local_network; do"
                        + " ip route replace \"$N\" dev \"$I\" table \"$t\" rto_min 30ms 2>/dev/null; done",
                "echo \"ap $I $F $A\"");
        Log.i("maOS", "dock: " + (out == null ? "no root" : out.trim()));
        // The last line: anything printed before it is not the answer.
        String last = out == null ? "" : out.trim().replaceAll("(?s).*\n", "");
        String[] w = last.split("\\s+");
        if (w.length < 3 || !w[0].equals("ap")) {
            wanted = false;
            stopAp();
            return;
        }
        // Android may put the network on the router's band instead (5 GHz):
        // the Pi 3B would never see it.
        if (w.length >= 4 && w[3].matches("\\d+") && Integer.parseInt(w[3]) > 3000) {
            Log.w("maOS", "dock: Android moved the network to " + w[3] + " MHz, the Dock cannot see it");
            wanted = false;
            stopAp();
            return;
        }
        if (!screen && !joining()) stopAp();       // the screen went off meanwhile
    }

    /** While the network is up: is the Dock on it? */
    private void check() {
        try {
            if (!ap) return;
            String out = SystemSetup.Root.runQuiet("dock check",
                    AP_IF, "[ -n \"$I\" ] || { echo none; exit 0; }",
                    // The Dock's address on it, for maOS on the Dock (DockLink).
                    "D=$(ip -4 neigh show dev \"$I\" 2>/dev/null | grep -E 'REACHABLE|STALE|DELAY' | sed -n 's/^\\([0-9.]*\\) .*/\\1/p' | head -1)",
                    // The Redmi's driver lists the network itself, and never the Dock:
                    // then the Dock is there if its address answers.
                    "N=$(iw dev \"$I\" station dump | grep '^Station' | grep -vc \"$(cat /sys/class/net/$I/address)\")",
                    "[ \"$N\" = 0 ] && [ -n \"$D\" ] && ping -c 1 -W 1 \"$D\" >/dev/null 2>&1 && N=1",
                    "echo \"n $N $D\"");
            long now = SystemClock.elapsedRealtime();
            if (out == null) return;
            out = out.trim().replaceAll("(?s).*\n", "");   // the last line only
            if (out.equals("none")) {               // Android took it down by itself
                Log.i("maOS", "dock: the network went away");
                if (dockSeen == 0) wanted = false;   // else made again, once
                stopAp();
                return;
            }
            String[] w = out.split("\\s+");
            if (w.length >= 2 && w[0].equals("n") && !w[1].equals("0")) {
                if (dockSeen == 0) Log.i("maOS", "dock: the Dock joined after " + (now - apSince) + " ms");
                dockSeen = now;
                DockLink l = link;
                if (l != null && w.length >= 3 && w[2].matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")) l.dockAt(w[2]);
            } else if (dockSeen == 0 ? now - apSince > JOIN_MS : now - dockSeen > GONE_MS) {
                Log.i("maOS", dockSeen == 0 ? "dock: the Dock never joined" : "dock: the Dock left");
                wanted = false;
                stopAp();
            }
        } finally {
            checking = false;
        }
    }

    private void stopAp() {
        DockLink l = link;
        if (l != null) l.gone();
        SystemSetup.Root.run("dock network off",
                "cmd wifi stop-softap >/dev/null 2>&1",
                "cmd wifi force-hi-perf-mode disabled >/dev/null 2>&1",
                "echo " + LOCK + " > /sys/power/wake_unlock 2>/dev/null",
                "true");
        ap = false;
    }
}
