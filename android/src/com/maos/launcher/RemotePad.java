package com.maos.launcher;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothHidDevice;
import android.bluetooth.BluetoothHidDeviceAppSdpSettings;
import android.bluetooth.BluetoothProfile;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.KeyEvent;
import android.view.MotionEvent;

import java.util.Arrays;

/**
 * This console as a Bluetooth controller of the other one (the Manette app,
 * docs/CONTROLLERS.md): the buttons it wears (the G8) are sent as any gamepad's,
 * so the Kubb sees one more controller, with nothing of maOS in between.
 *
 * Paired once, from the Kubb's Manettes, while this is open; then it comes back
 * by itself. Home: a short press is the controller's, a long one leaves.
 * All on the main thread.
 */
final class RemotePad {

    /** "pairing" (never paired), "connecting", "connected", "error", "off" (left with Home). */
    interface Listener { void state(String state); }

    private static final String PREFS = "remote-pad", HOST = "host";
    private static final long LEAVE_MS = 800, PRESS_MS = 60, RETRY_MS = 8000;

    // 15 buttons as Linux numbers a gamepad's (1 is the bottom one), the
    // cross, two sticks, then the brake and the gas: the triggers, apart from
    // the right stick (dock/pads.py, Pad).
    private static final byte[] DESCRIPTOR = bytes(
            0x05, 0x01, 0x09, 0x05, 0xA1, 0x01,
            0x05, 0x09, 0x19, 0x01, 0x29, 0x0F, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01, 0x95, 0x0F, 0x81, 0x02,
            0x95, 0x01, 0x81, 0x03,
            0x05, 0x01, 0x09, 0x39, 0x15, 0x00, 0x25, 0x07, 0x35, 0x00, 0x46, 0x3B, 0x01, 0x65, 0x14,
            0x75, 0x04, 0x95, 0x01, 0x81, 0x42, 0x65, 0x00, 0x45, 0x00, 0x81, 0x03,
            0x09, 0x30, 0x09, 0x31, 0x09, 0x32, 0x09, 0x35, 0x15, 0x00, 0x26, 0xFF, 0x00,
            0x75, 0x08, 0x95, 0x04, 0x81, 0x02,
            0x05, 0x02, 0x09, 0xC5, 0x09, 0xC4, 0x95, 0x02, 0x81, 0x02,
            0xC0);
    private static final int NO_WAY = 8;

    private final Context ctx;
    private final Listener listener;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private volatile boolean on;
    private BluetoothHidDevice hid;
    private BluetoothDevice host;            // connected now, or null
    private boolean registered;
    private String told = "";

    private int buttons, keyWays;            // keyWays: a cross sent as keys (up 1, right 2, down 4, left 8)
    private int hatX, hatY;
    private final int[] axes = { 128, 128, 128, 128, 0, 0 };
    private byte[] sent;

    RemotePad(Context ctx, Listener listener) {
        this.ctx = ctx;
        this.listener = listener;
    }

    boolean on() { return on; }

    // --------------------------------------------------------- On and off ----
    void start() {
        if (on) return;
        BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
        if (a == null) { say("error"); return; }
        on = true;
        told = "";
        rest();
        IntentFilter f = new IntentFilter(BluetoothDevice.ACTION_PAIRING_REQUEST);
        f.addAction(BluetoothAdapter.ACTION_STATE_CHANGED);
        f.setPriority(IntentFilter.SYSTEM_HIGH_PRIORITY - 1);   // before Android's own window
        ctx.registerReceiver(receiver, f);
        say(paired() == null ? "pairing" : "connecting");
        if (a.isEnabled()) open(); else a.enable();             // open() follows STATE_ON
    }

    void stop() {
        if (!on) return;
        release();
        on = false;
        handler.removeCallbacksAndMessages(null);
        ctx.unregisterReceiver(receiver);
        visible(false);
        BluetoothHidDevice h = hid;
        BluetoothDevice d = host;
        hid = null;
        host = null;
        registered = false;
        if (h == null) return;
        if (d != null) h.disconnect(d);
        // After the last report and the goodbye have left.
        handler.postDelayed(() -> {
            if (on) return;                  // opened again meanwhile: the same registration serves
            h.unregisterApp();
            BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
            if (a != null) a.closeProfileProxy(BluetoothProfile.HID_DEVICE, h);
        }, 300);
    }

    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) {
            if (BluetoothAdapter.ACTION_STATE_CHANGED.equals(i.getAction())) {
                int s = i.getIntExtra(BluetoothAdapter.EXTRA_STATE, 0);
                if (s == BluetoothAdapter.STATE_ON) open();
                else if (s == BluetoothAdapter.STATE_OFF) { hid = null; host = null; registered = false; say("error"); }
                return;
            }
            // Only while the Manette app is open and not connected.
            BluetoothDevice d = i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
            if (d == null || host != null) return;
            try {
                d.setPairingConfirmation(true);
                if (isOrderedBroadcast()) abortBroadcast();
                Log.i("maOS", "remote pad: pairing confirmed");
            } catch (Exception e) {
                Log.w("maOS", "remote pad: confirm: " + e);
            }
        }
    };

    /** maOS is in front again. Android takes the role back from an app that is
     *  not (the screen off): it is asked again here, and the call goes on. */
    void resume() {
        if (!on || host != null) return;
        handler.removeCallbacks(connect);
        handler.post(connect);
    }

    /** Becomes a controller; refused (no harm) when it is one already, or not in front. */
    private void register() {
        hid.registerApp(new BluetoothHidDeviceAppSdpSettings("maOS", "Manette", "maOS",
                BluetoothHidDevice.SUBCLASS2_GAMEPAD, DESCRIPTOR), null, null, handler::post, callback);
    }

    private void open() {
        BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
        boolean asked = a.getProfileProxy(ctx, new BluetoothProfile.ServiceListener() {
            @Override public void onServiceConnected(int profile, BluetoothProfile proxy) {
                handler.post(() -> {
                    if (!on) { a.closeProfileProxy(BluetoothProfile.HID_DEVICE, proxy); return; }
                    hid = (BluetoothHidDevice) proxy;
                    handler.removeCallbacks(connect);
                    handler.post(connect);
                });
            }
            @Override public void onServiceDisconnected(int profile) {
                handler.post(() -> { hid = null; host = null; registered = false; });
            }
        }, BluetoothProfile.HID_DEVICE);
        if (!asked) say("error");
    }

    private final BluetoothHidDevice.Callback callback = new BluetoothHidDevice.Callback() {
        @Override public void onAppStatusChanged(BluetoothDevice d, boolean is) {
            registered = is;
            if (!on || !is) return;
            handler.removeCallbacks(connect);
            handler.post(connect);
        }
        @Override public void onConnectionStateChanged(BluetoothDevice d, int state) {
            if (!on) return;
            if (state == BluetoothProfile.STATE_CONNECTED) {
                host = d;
                ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(HOST, d.getAddress()).apply();
                visible(false);
                sent = null;
                send();
                say("connected");
            } else if (state == BluetoothProfile.STATE_DISCONNECTED) {
                host = null;
                say(paired() == null ? "pairing" : "connecting");
                handler.removeCallbacks(connect);
                handler.postDelayed(connect, RETRY_MS);
            }
        }
        @Override public void onGetReport(BluetoothDevice d, byte type, byte id, int size) {
            if (hid != null) hid.replyReport(d, type, id, report());
        }
    };

    /** Calls the Kubb until it answers: it may be asleep, or on its way. */
    private final Runnable connect = new Runnable() {
        @Override public void run() {
            if (!on || host != null || hid == null) return;
            handler.postDelayed(this, RETRY_MS);
            if (!registered) { register(); return; }         // onAppStatusChanged goes on
            // Seen all along: the Kubb may have forgotten it, and pairs it again.
            visible(true);
            BluetoothDevice d = paired();
            if (d != null) hid.connect(d);
            else say("pairing");
        }
    };

    /** The console it is paired with; null: none, or forgotten since. */
    private BluetoothDevice paired() {
        String address = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString(HOST, null);
        BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
        if (address == null || a == null) return null;
        if (!a.isEnabled()) return a.getRemoteDevice(address);
        for (BluetoothDevice d : a.getBondedDevices()) if (d.getAddress().equals(address)) return d;
        return null;
    }

    /** Seen by a search on the Kubb, or not (Android's system call: maOS is a system app). */
    private void visible(boolean yes) {
        BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
        if (a == null || !a.isEnabled()) return;
        int mode = yes ? BluetoothAdapter.SCAN_MODE_CONNECTABLE_DISCOVERABLE : BluetoothAdapter.SCAN_MODE_CONNECTABLE;
        if (a.getScanMode() == mode) return;
        try {
            Object r = BluetoothAdapter.class.getMethod("setScanMode", int.class).invoke(a, mode);
            Log.i("maOS", "remote pad: visible " + yes + ": " + r);
        } catch (Exception e) {
            Log.w("maOS", "remote pad: visible: " + (e.getCause() != null ? e.getCause() : e));
        }
    }

    private void say(String state) {
        if (state.equals(told)) return;
        told = state;
        Log.i("maOS", "remote pad: " + state);
        listener.state(state);
    }

    // -------------------------------------------------------- The buttons ----
    private static int bit(int key) {
        switch (key) {
            case KeyEvent.KEYCODE_BUTTON_A: return 0;
            case KeyEvent.KEYCODE_BUTTON_B: return 1;
            case KeyEvent.KEYCODE_BUTTON_X: return 3;
            case KeyEvent.KEYCODE_BUTTON_Y: return 4;
            case KeyEvent.KEYCODE_BUTTON_L1: return 6;
            case KeyEvent.KEYCODE_BUTTON_R1: return 7;
            case KeyEvent.KEYCODE_BUTTON_L2: return 8;
            case KeyEvent.KEYCODE_BUTTON_R2: return 9;
            case KeyEvent.KEYCODE_BUTTON_SELECT: return 10;
            case KeyEvent.KEYCODE_BUTTON_START: return 11;
            case KeyEvent.KEYCODE_BUTTON_THUMBL: return 13;
            case KeyEvent.KEYCODE_BUTTON_THUMBR: return 14;
            default: return -1;
        }
    }
    private static final int HOME = 1 << 12;

    private final Runnable leave = () -> { stop(); say("off"); };
    private final Runnable homeUp = () -> { buttons &= ~HOME; send(); };
    private boolean homeDown;

    void key(KeyEvent e) {
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN;
        if (e.getRepeatCount() > 0) return;
        int k = e.getKeyCode();
        if (k == KeyEvent.KEYCODE_BUTTON_MODE) {
            handler.removeCallbacks(leave);
            if (down) handler.postDelayed(leave, LEAVE_MS);
            else if (homeDown) { buttons |= HOME; send(); handler.postDelayed(homeUp, PRESS_MS); }
            homeDown = down;
            return;
        }
        int way = k == KeyEvent.KEYCODE_DPAD_UP ? 1 : k == KeyEvent.KEYCODE_DPAD_RIGHT ? 2
                : k == KeyEvent.KEYCODE_DPAD_DOWN ? 4 : k == KeyEvent.KEYCODE_DPAD_LEFT ? 8 : 0;
        int b = bit(k);
        if (way != 0) keyWays = down ? keyWays | way : keyWays & ~way;
        else if (b >= 0) buttons = down ? buttons | 1 << b : buttons & ~(1 << b);
        else return;
        send();
    }

    void motion(MotionEvent e) {
        hatX = Math.round(e.getAxisValue(MotionEvent.AXIS_HAT_X));
        hatY = Math.round(e.getAxisValue(MotionEvent.AXIS_HAT_Y));
        axes[0] = stick(e.getAxisValue(MotionEvent.AXIS_X));
        axes[1] = stick(e.getAxisValue(MotionEvent.AXIS_Y));
        axes[2] = stick(e.getAxisValue(MotionEvent.AXIS_Z));
        axes[3] = stick(e.getAxisValue(MotionEvent.AXIS_RZ));
        axes[4] = trigger(Math.max(e.getAxisValue(MotionEvent.AXIS_LTRIGGER), e.getAxisValue(MotionEvent.AXIS_BRAKE)));
        axes[5] = trigger(Math.max(e.getAxisValue(MotionEvent.AXIS_RTRIGGER), e.getAxisValue(MotionEvent.AXIS_GAS)));
        send();
    }

    /** Nothing stays pushed: the controller gone, the screen off. */
    void release() {
        rest();
        send();
    }

    private void rest() {
        handler.removeCallbacks(leave);
        handler.removeCallbacks(homeUp);
        homeDown = false;
        buttons = keyWays = hatX = hatY = 0;
        Arrays.fill(axes, 0, 4, 128);
        axes[4] = axes[5] = 0;
    }

    private static int stick(float v) { return Math.max(0, Math.min(255, Math.round(v * 127.5f + 127.5f))); }
    private static int trigger(float v) { return Math.max(0, Math.min(255, Math.round(v * 255))); }

    private byte[] report() {
        int x = hatX != 0 ? hatX : ((keyWays & 2) != 0 ? 1 : 0) - ((keyWays & 8) != 0 ? 1 : 0);
        int y = hatY != 0 ? hatY : ((keyWays & 4) != 0 ? 1 : 0) - ((keyWays & 1) != 0 ? 1 : 0);
        return bytes(buttons & 0xFF, buttons >> 8, way(x, y), axes[0], axes[1], axes[2], axes[3], axes[4], axes[5]);
    }

    /** The cross as a hat: 0 up, then clockwise. */
    static int way(int x, int y) {
        if (x == 0 && y == 0) return NO_WAY;
        return y < 0 ? (x < 0 ? 7 : x > 0 ? 1 : 0) : y > 0 ? (x < 0 ? 5 : x > 0 ? 3 : 4) : (x > 0 ? 2 : 6);
    }

    private void send() {
        if (hid == null || host == null) return;
        byte[] r = report();
        if (Arrays.equals(r, sent)) return;
        if (hid.sendReport(host, 0, r)) sent = r;
    }

    private static byte[] bytes(int... v) {
        byte[] b = new byte[v.length];
        for (int i = 0; i < v.length; i++) b[i] = (byte) v[i];
        return b;
    }
}
