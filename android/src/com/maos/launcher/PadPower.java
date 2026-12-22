package com.maos.launcher;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.BatteryManager;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import android.view.InputDevice;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * A USB controller (the GameSir G8) has no battery: the phone powers it
 * through its USB-C port, screen off too, and keeps the USB host awake, so
 * the console never sleeps (docs/CONTROLLERS.md, "Standby").
 *
 * The family console's kernel has a switch for it (docs/CRDROID.md, "The
 * kernel"): 1 cuts the port's 5 V and stops the USB host, 0 brings them back.
 * maOS cuts at screen off when a USB controller is plugged in and the phone
 * is not charging, and brings it back at screen on and at every start of
 * maOS (in case maOS stopped in between). Without root, or with a kernel
 * without the switch, nothing happens.
 *
 * Root commands run one after the other on one thread, so a quick off then
 * on always ends on.
 */
final class PadPower {

    static final String HOLD = "/sys/class/usbpd/usbpd0/vbus_hold_off";

    private static final ExecutorService ONE = Executors.newSingleThreadExecutor();
    private static volatile boolean held;
    // The controller comes back after the screen comes on: no toast for that.
    private static volatile long quietUntil;

    private PadPower() { }

    /** Screen off: cut the port if a USB controller is plugged in. Android
     *  may hand maOS a "screen off" late, once the screen is back on (seen
     *  on the console: one second after waking up): the screen's real state
     *  decides. */
    static void screenOff(Context ctx) {
        PowerManager power = (PowerManager) ctx.getSystemService(Context.POWER_SERVICE);
        if (power != null && power.isInteractive()) {
            Log.i("maOS", "pad power: late screen off, the screen is on");
            return;
        }
        if (!usbControllerPlugged(ctx) || charging(ctx)) return;
        held = true;
        ONE.execute(() -> SystemSetup.Root.run("pad power off",
                "if [ -w " + HOLD + " ]; then echo 1 > " + HOLD + "; fi"));
    }

    /** Screen on, or maOS back in front: power the port again (only if
     *  maOS cut it). */
    static void screenOn() {
        if (!held) return;
        held = false;
        quietUntil = SystemClock.elapsedRealtime() + 5000;
        ONE.execute(PadPower::release);
    }

    /** maOS starts: never leave the port cut by an earlier run. */
    static void restore() {
        ONE.execute(PadPower::release);
    }

    /** True for a few seconds after the screen comes on: the controller
     *  coming back then is not news (no toast). */
    static boolean quiet() {
        return SystemClock.elapsedRealtime() < quietUntil;
    }

    private static void release() {
        SystemSetup.Root.run("pad power on",
                "if [ -e " + HOLD + " ] && [ \"$(cat " + HOLD + ")\" != 0 ]; then echo 0 > " + HOLD + "; fi");
    }

    /** A controller whose USB ids match a device on the USB port. A Bluetooth
     *  pad, or a USB key alone, does not count. */
    private static boolean usbControllerPlugged(Context ctx) {
        UsbManager usb = (UsbManager) ctx.getSystemService(Context.USB_SERVICE);
        if (usb == null) return false;
        for (UsbDevice u : usb.getDeviceList().values()) {
            for (InputDevice d : Pads.controllers()) {
                if (d.getVendorId() == u.getVendorId() && d.getProductId() == u.getProductId()) return true;
            }
        }
        return false;
    }

    /** Plugged into a charger (through the G8's own charging port too): the
     *  port then brings power in, nothing to cut. */
    private static boolean charging(Context ctx) {
        Intent battery = ctx.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        int plugged = battery == null ? 0 : battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
        if (plugged != 0) Log.i("maOS", "pad power: charging, port left on");
        return plugged != 0;
    }
}
