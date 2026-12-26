package com.maos.launcher;

import android.view.KeyEvent;
import android.view.MotionEvent;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/**
 * The controllers in a game app (docs/CONTROLLERS.md, "In apps"): every
 * button of every controller, pressed and released, as GameActivity gives
 * them to the emulators; whose it is, the listener says (Pads.port). A button is told
 * once when it goes down and once when it comes up, whether it comes as a key
 * (buttons, a cross sent as keys) or as a motion (the cross as a hat, the left
 * stick, the triggers).
 */
final class AppPad {

    interface Listener {
        void button(int device, String name, boolean pressed);
    }

    private final Listener listener;
    private final Map<Integer, Set<String>> keys = new HashMap<>();   // per controller
    private final Map<Integer, Set<String>> axes = new HashMap<>();
    private final Map<Integer, Set<String>> told = new HashMap<>();

    AppPad(Listener listener) { this.listener = listener; }

    /** A button of a controller; false when it is none of a game's. */
    boolean key(KeyEvent e) {
        String name = Pads.appButton(e.getKeyCode());
        if (name == null) return false;
        Set<String> down = get(keys, e.getDeviceId());
        if (e.getAction() == KeyEvent.ACTION_DOWN) down.add(name);
        else if (e.getAction() == KeyEvent.ACTION_UP) down.remove(name);
        changed(e.getDeviceId());
        return true;
    }

    /** The cross, left stick and triggers moved. */
    void motion(MotionEvent e) {
        Set<String> now = get(axes, e.getDeviceId());
        now.clear();
        int[] d = Pads.direction(e);
        if (d[0] < 0) now.add("left");
        if (d[0] > 0) now.add("right");
        if (d[1] < 0) now.add("up");
        if (d[1] > 0) now.add("down");
        if (Math.max(e.getAxisValue(MotionEvent.AXIS_LTRIGGER), e.getAxisValue(MotionEvent.AXIS_BRAKE)) > 0.5f) now.add("l2");
        if (Math.max(e.getAxisValue(MotionEvent.AXIS_RTRIGGER), e.getAxisValue(MotionEvent.AXIS_GAS)) > 0.5f) now.add("r2");
        changed(e.getDeviceId());
    }

    /** A controller gone (off, out of reach): nothing stays pushed. */
    void gone(int device) {
        keys.remove(device);
        axes.remove(device);
        if (told.containsKey(device)) changed(device);
        keys.remove(device);
        axes.remove(device);
        told.remove(device);
    }

    /** The app closed: everything starts again up. */
    void reset() {
        keys.clear();
        axes.clear();
        told.clear();
    }

    private void changed(int device) {
        Set<String> now = new HashSet<>(get(keys, device));
        now.addAll(get(axes, device));
        Set<String> before = get(told, device);
        if (now.equals(before)) return;
        for (String b : before) if (!now.contains(b)) listener.button(device, b, false);
        for (String b : now) if (!before.contains(b)) listener.button(device, b, true);
        told.put(device, now);
    }

    private static Set<String> get(Map<Integer, Set<String>> m, int device) {
        Set<String> s = m.get(device);
        if (s == null) { s = new HashSet<>(); m.put(device, s); }
        return s;
    }
}
