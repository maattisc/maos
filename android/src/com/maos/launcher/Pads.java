package com.maos.launcher;

import android.content.Context;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.Handler;
import android.os.Looper;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Physical controllers (docs/CONTROLLERS.md): a DualShock 4 over Bluetooth,
 * the GameSir G8 over USB-C, any standard Android gamepad. Android gives them
 * all the same key codes and axes; this class turns them into what maOS
 * needs:
 *  - in a game: the button at the same place as the console's (bottom = B,
 *    right = A, as on Nintendo pads), and a player number per controller;
 *  - in maOS's menus: a few words (up, down, left, right, ok, back, home,
 *    menu, prev, next), held directions repeating like a keyboard.
 */
final class Pads {

    private Pads() { }

    /** True for a key or motion that comes from a gamepad or joystick. */
    static boolean isPad(int source) {
        return (source & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                || (source & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK;
    }

    /** True for a device that is a controller: external (Bluetooth, USB), not
     *  the phone's own parts (the Redmi's fingerprint sensor says JOYSTICK). */
    static boolean isController(InputDevice d) {
        return d != null && !d.isVirtual() && d.isExternal() && isPad(d.getSources());
    }

    /** The controllers plugged in or paired and connected now. */
    static List<InputDevice> controllers() {
        List<InputDevice> out = new ArrayList<>();
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (isController(d)) out.add(d);
        }
        return out;
    }

    private static final Seats SEATS = new Seats();
    private static final Map<Integer, String> IDS = new ConcurrentHashMap<>();   // those gone too: their buttons are let go
    private static volatile boolean held;
    private static volatile Set<Integer> usb = new HashSet<>();   // what is on the USB port, by its ids
    private static volatile String own;                           // the console's own controller

    /** Looks at the USB port, where the console's own controller is (the G8):
     *  at start, and when a controller comes or goes. */
    static void look(Context ctx) {
        UsbManager manager = (UsbManager) ctx.getSystemService(Context.USB_SERVICE);
        Set<Integer> now = new HashSet<>();
        if (manager != null) for (UsbDevice d : manager.getDeviceList().values()) now.add(d.getVendorId() << 16 | d.getProductId());
        usb = now;
        for (InputDevice d : controllers()) {
            if (now.contains(d.getVendorId() << 16 | d.getProductId())) { own = id(d.getId()); break; }
        }
        settle();
    }

    /** The controllers for the Dock: [{id, name, own}]. */
    static JSONArray list() throws JSONException {
        JSONArray out = new JSONArray();
        for (InputDevice d : controllers()) {
            String id = id(d.getId());
            out.put(new JSONObject().put("id", id).put("name", d.getName()).put("own", id != null && id.equals(own)));
        }
        return out;
    }

    /** What a controller is, the same each time it comes back (Android's
     *  descriptor: its serial number or address, hashed); null: unknown. */
    static String id(int deviceId) {
        InputDevice d = InputDevice.getDevice(deviceId);
        if (d == null) return IDS.get(deviceId);
        String s = d.getDescriptor();
        if (s == null || s.isEmpty()) s = d.getName();
        if (s.length() > 16) s = s.substring(0, 16);
        IDS.put(deviceId, s);
        return s;
    }

    /** A game (or an app that took the controllers) starts or ends: seats are kept meanwhile. */
    static void hold(boolean on) {
        settle();
        held = on;
        settle();
    }

    private static void settle() {
        List<String> here = new ArrayList<>();
        for (InputDevice d : controllers()) here.add(id(d.getId()));
        SEATS.settle(here, held, own);
    }

    /** Player number (0 = player 1) of a controller (Seats), or -1: no player's. */
    static int port(int deviceId) {
        settle();
        String id = id(deviceId);
        return id == null ? -1 : SEATS.of(id);
    }

    /**
     * Android names face buttons like an Xbox pad (A at the bottom, B on the
     * right); libretro like a Super Nintendo (B at the bottom, A on the
     * right). Swap them so each button keeps its place: the bottom one is B
     * on the NES and Game Boy, B on the Mega Drive's A/B/C row, and so on.
     */
    static int retroKey(int keyCode) {
        switch (keyCode) {
            case KeyEvent.KEYCODE_BUTTON_A: return KeyEvent.KEYCODE_BUTTON_B;
            case KeyEvent.KEYCODE_BUTTON_B: return KeyEvent.KEYCODE_BUTTON_A;
            case KeyEvent.KEYCODE_BUTTON_X: return KeyEvent.KEYCODE_BUTTON_Y;
            case KeyEvent.KEYCODE_BUTTON_Y: return KeyEvent.KEYCODE_BUTTON_X;
            default: return keyCode;
        }
    }

    /** The direction pad of a motion: the hat (cross) if pressed, else the
     *  left stick past its middle. {x, y}, each -1, 0 or 1. */
    static int[] direction(MotionEvent e) {
        float x = e.getAxisValue(MotionEvent.AXIS_HAT_X);
        float y = e.getAxisValue(MotionEvent.AXIS_HAT_Y);
        if (Math.abs(x) < 0.5f && Math.abs(y) < 0.5f) {
            x = e.getAxisValue(MotionEvent.AXIS_X);
            y = e.getAxisValue(MotionEvent.AXIS_Y);
        }
        return new int[] { x > 0.5f ? 1 : x < -0.5f ? -1 : 0, y > 0.5f ? 1 : y < -0.5f ? -1 : 0 };
    }

    /** maOS's word for a button in its menus, or null when it has none. */
    static String menuWord(int keyCode) {
        switch (keyCode) {
            case KeyEvent.KEYCODE_DPAD_UP: return "up";
            case KeyEvent.KEYCODE_DPAD_DOWN: return "down";
            case KeyEvent.KEYCODE_DPAD_LEFT: return "left";
            case KeyEvent.KEYCODE_DPAD_RIGHT: return "right";
            case KeyEvent.KEYCODE_BUTTON_A: case KeyEvent.KEYCODE_DPAD_CENTER: return "ok";   // bottom: Cross, A
            case KeyEvent.KEYCODE_BUTTON_B: return "back";                                    // right: Circle, B
            case KeyEvent.KEYCODE_BUTTON_MODE: return "home";                                 // PS, Home
            case KeyEvent.KEYCODE_BUTTON_START: return "menu";                                // Options, Start
            case KeyEvent.KEYCODE_BUTTON_L1: return "prev";
            case KeyEvent.KEYCODE_BUTTON_R1: return "next";
            default: return null;
        }
    }

    /**
     * A button's name for a game app (docs/CONTROLLERS.md, "In apps"), by
     * its place: south, east, west, north (Cross, Circle, Square, Triangle on
     * a DualShock; A, B, X, Y on an Xbox pad), l1, r1, l2, r2, l3, r3, start,
     * select, and the cross (up, down, left, right). null for the others.
     */
    static String appButton(int keyCode) {
        switch (keyCode) {
            case KeyEvent.KEYCODE_BUTTON_A: return "south";
            case KeyEvent.KEYCODE_BUTTON_B: return "east";
            case KeyEvent.KEYCODE_BUTTON_X: return "west";
            case KeyEvent.KEYCODE_BUTTON_Y: return "north";
            case KeyEvent.KEYCODE_BUTTON_L1: return "l1";
            case KeyEvent.KEYCODE_BUTTON_R1: return "r1";
            case KeyEvent.KEYCODE_BUTTON_L2: return "l2";
            case KeyEvent.KEYCODE_BUTTON_R2: return "r2";
            case KeyEvent.KEYCODE_BUTTON_THUMBL: return "l3";
            case KeyEvent.KEYCODE_BUTTON_THUMBR: return "r3";
            case KeyEvent.KEYCODE_BUTTON_START: return "start";
            case KeyEvent.KEYCODE_BUTTON_SELECT: return "select";
            case KeyEvent.KEYCODE_DPAD_UP: return "up";
            case KeyEvent.KEYCODE_DPAD_DOWN: return "down";
            case KeyEvent.KEYCODE_DPAD_LEFT: return "left";
            case KeyEvent.KEYCODE_DPAD_RIGHT: return "right";
            default: return null;
        }
    }

    /**
     * Turns stick and cross motions into menu words, a held direction
     * repeating (first after 300 ms, then every 90 ms).
     */
    static final class Repeater {
        interface Listener { void word(String word); }

        private final Handler handler = new Handler(Looper.getMainLooper());
        private final Listener listener;
        private String held;
        private final Runnable repeat = new Runnable() {
            @Override public void run() {
                if (held == null) return;
                listener.word(held);
                handler.postDelayed(this, 90);
            }
        };

        Repeater(Listener listener) { this.listener = listener; }

        void motion(MotionEvent e) {
            String w = way(e.getAxisValue(MotionEvent.AXIS_HAT_X), e.getAxisValue(MotionEvent.AXIS_HAT_Y), null);
            if (w == null) w = way(e.getAxisValue(MotionEvent.AXIS_X), e.getAxisValue(MotionEvent.AXIS_Y), held);
            if (w == null ? held == null : w.equals(held)) return;
            handler.removeCallbacks(repeat);
            held = w;
            if (w == null) return;
            listener.word(w);
            handler.postDelayed(repeat, 300);
        }

        /** The way the stick is pushed: the axis pushed most, past 0.55. The
         *  one held stays until the stick is back under 0.35, or clearly goes
         *  another way: a stick trembling at the limit, or a little askew,
         *  moved the ring (and sounded) several times for one push. */
        static String way(float x, float y, String held) {
            float ax = Math.abs(x), ay = Math.abs(y);
            float along = held == null ? 0 : held.equals("up") ? -y : held.equals("down") ? y : held.equals("left") ? -x : x;
            float across = held == null ? 0 : held.equals("up") || held.equals("down") ? ax : ay;
            if (along > 0.35f && across < along + 0.2f) return held;
            if (Math.max(ax, ay) < 0.55f) return null;
            return ay > ax ? (y < 0 ? "up" : "down") : (x < 0 ? "left" : "right");
        }

        void stop() {
            handler.removeCallbacks(repeat);
            held = null;
        }
    }
}
