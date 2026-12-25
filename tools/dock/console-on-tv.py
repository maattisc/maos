#!/usr/bin/env python3
"""maOS Dock (docs/DOCK.md, "The whole console on the TV"), Dock side.

No network needed, neither the router nor the Internet. While a TV is on
(tv_on.py) and the console's own Wi-Fi network is not joined yet, the Dock sends a
small Bluetooth Low Energy announcement (a maOS service id, nothing else) and
looks for that network every few seconds. The console, screen on, sees the
announcement and makes the network (Dock.java in maOS). The Dock joins it
(direct0, made by direct-on.sh), stops the announcement, and shows the
console's screen on the TV with its sound, over the web kiosk. When the
network goes, the kiosk comes back. Runs as the kiosk's user:
console-on-tv.service.

maOS on the Dock (docs/DOCKED.md): when the Dock has maOS's shell too
(~/dock/link.key, dock/maos-dock.py), the console links to it over the same
network and the TV shows maOS itself: no picture is sent. scrcpy then only
stands in for a console that does not link within LINK_WAIT_S (one without
the key), and only if it is installed. The same file runs on the Raspberry Pi
(direct0, beside its home Wi-Fi) and on the Kubb (its Wi-Fi card itself,
IFACE= in direct.cfg).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

import tv_on

HOME = os.path.expanduser("~")


def cfg(name, default):
    """A line of direct.cfg (made by the Dock's install): ~/dock/, else the Pi's ~/scrcpy/."""
    for path in (f"{HOME}/dock/direct.cfg", f"{HOME}/scrcpy/direct.cfg"):
        try:
            for line in open(path):
                if line.startswith(name + "="):
                    return line.strip()[len(name) + 1:]
        except OSError:
            pass
    return default


LINK = cfg("IFACE", "direct0")
SSID = cfg("SSID", "maos-direct")
# maOS on the Dock: its shell's page tells whether the console is linked.
MAOS = os.path.exists(f"{HOME}/dock/link.key")
MAOS_STATE = "http://127.0.0.1:8480/state"
LINK_WAIT_S = 15
# maOS's own id, the same in Dock.java. Says "a maOS Dock is here", nothing
# about whose.
SERVICE = "2b73e495-503d-4e01-8e69-47f8b3e326a2"
LOOK_S = 4          # how often to look for the console's network meanwhile
ENV = dict(os.environ, XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}", WAYLAND_DISPLAY="wayland-0",
           SDL_VIDEO_DRIVER="wayland")
if os.path.exists("/proc/device-tree/model") and "Raspberry" in open("/proc/device-tree/model").read():
    ENV.update(SDL_AUDIO_DRIVER="alsa", ALSA_CARD="vc4hdmi")   # the Pi's HDMI sound, no sound server
# Constant bit rate and no regular key frame: bursts of 15 Mbit/s choked the
# Wi-Fi at each change of scene. The buffers hide what is left.
SCRCPY_BIN = f"{HOME}/.local/bin/scrcpy" if os.path.exists(f"{HOME}/.local/bin/scrcpy") else shutil.which("scrcpy")
SCRCPY = [SCRCPY_BIN, "--max-size", "1024", "--max-fps", "60",
          "--video-bit-rate", "4M", "--video-codec-options=bitrate-mode=2,i-frame-interval=600",
          "--video-buffer=50", "--audio-buffer=80", "--audio-output-buffer=20",
          "--fullscreen", "--mouse=disabled"]


def run(*cmd, timeout=8):
    try:
        return subprocess.run(cmd, env=ENV, capture_output=True, text=True, timeout=timeout).stdout
    except (subprocess.TimeoutExpired, OSError):
        return ""


def tv():
    """A TV on HDMI, and the kiosk there to draw on it."""
    plugged = any(open(f).read().strip() == "connected"
                  for f in glob.glob("/sys/class/drm/card*-HDMI-*/status") + glob.glob("/sys/class/drm/card*-DP-*/status"))
    return plugged and os.path.exists(f"{ENV['XDG_RUNTIME_DIR']}/{ENV['WAYLAND_DISPLAY']}")


def mode(m):
    out = run("wlr-randr").split(" ", 1)[0]
    if out:
        run("wlr-randr", "--output", out, "--mode", m)


def kiosk_mode():
    """The mode the kiosk's session.sh chooses: a TV that comes back after
    being off takes its own preferred one, sometimes wrong (1920x1200)."""
    try:
        m = open(f"{HOME}/dock/mode").readline().strip()
    except OSError:
        m = ""
    mode(m or "1920x1080")


def linked():
    """On the console's network: the card up, and on maos-direct (on the Kubb,
    the same card also joins the home Wi-Fi while the console is away)."""
    try:
        if open(f"/sys/class/net/{LINK}/carrier").read().strip() != "1":
            return False
    except OSError:   # the interface is down
        return False
    return run("nmcli", "-g", "GENERAL.CONNECTION", "device", "show", LINK).strip() == "maos-direct"


def console():
    """The console's address on the direct link, "" without it."""
    # The carrier first: the address stays 15 s after the network is gone.
    if not linked():
        return ""
    if " inet " not in run("ip", "-4", "addr", "show", LINK):
        return ""
    m = re.search(r"dhcp_server_identifier = ([0-9.]+)", run("nmcli", "-g", "DHCP4.OPTION", "device", "show", LINK))
    return m.group(1) if m else ""


def look():
    """Join the console's network if the last scan saw it, then scan again.
    By itself NetworkManager looks only every 2 minutes after a while."""
    seen = run("nmcli", "-t", "-f", "SSID", "device", "wifi", "list", "ifname", LINK, "--rescan", "no").splitlines()
    if SSID in seen:
        print("the console's network is there", flush=True)
        run("nmcli", "connection", "up", "maos-direct", "ifname", LINK, timeout=25)
    else:
        run("nmcli", "device", "wifi", "rescan", "ifname", LINK)


class Beacon(dbus.service.Object):
    """The BLE announcement, through BlueZ (LEAdvertisingManager1). Not
    connectable, no name. The Pi 3B's chip shares its radio between
    Bluetooth and 2.4 GHz Wi-Fi: the announcement stops while the console is
    shown. BlueZ drops it by itself if this program stops."""

    PATH = "/com/maos/dock/beacon"

    def __init__(self):
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        self.bus = dbus.SystemBus()
        super().__init__(self.bus, self.PATH)
        self.want = False      # asked by the main loop
        self.on = False        # registered with BlueZ
        self.busy = False      # a call to BlueZ on its way
        self.tried = 0.0
        threading.Thread(target=GLib.MainLoop().run, daemon=True).start()

    def set(self, want):
        """From the main loop, every second: retried every 10 s if BlueZ refused."""
        if want != self.want or (want != self.on and time.monotonic() - self.tried > 10):
            self.want = want
            GLib.idle_add(self._apply)

    def _apply(self):
        if self.busy or self.want == self.on:
            return False
        self.tried = time.monotonic()
        try:
            adapter = self.bus.get_object("org.bluez", "/org/bluez/hci0")
            mgr = dbus.Interface(adapter, "org.bluez.LEAdvertisingManager1")
            if self.want:
                props = dbus.Interface(adapter, "org.freedesktop.DBus.Properties")
                if not props.Get("org.bluez.Adapter1", "Powered"):
                    props.Set("org.bluez.Adapter1", "Powered", dbus.Boolean(True))
        except dbus.DBusException as e:
            print(f"bluetooth: {e.get_dbus_name()}: {e}", flush=True)
            return False
        self.busy = True
        if self.want:
            mgr.RegisterAdvertisement(self.PATH, {}, reply_handler=lambda: self._done(True),
                                      error_handler=lambda e: self._failed(e, False))
        else:
            mgr.UnregisterAdvertisement(self.PATH, reply_handler=lambda: self._done(False),
                                        error_handler=lambda e: self._failed(e, False))
        return False

    def _done(self, on):
        self.on, self.busy = on, False
        print("announcing" if on else "announcement stopped", flush=True)
        GLib.idle_add(self._apply)   # asked otherwise meanwhile

    def _failed(self, e, on):
        self.on, self.busy = on, False
        print(f"bluetooth: {e.get_dbus_name()}: {e}", flush=True)

    @dbus.service.method("org.freedesktop.DBus.Properties", in_signature="s", out_signature="a{sv}")
    def GetAll(self, interface):
        return {"Type": dbus.String("broadcast"),
                "ServiceUUIDs": dbus.Array([SERVICE], signature="s"),
                # Often enough for the console's low power scan to catch it soon.
                "MinInterval": dbus.UInt32(100), "MaxInterval": dbus.UInt32(150)}

    @dbus.service.method("org.bluez.LEAdvertisement1")
    def Release(self):
        self.on = False


def home():
    """A network other than the console's, where the TV may answer."""
    return not linked() and bool(run("ip", "-4", "route", "show", "default").strip())


def maos_linked():
    """maOS's shell on this Dock has the console (dock/maos-dock.py)."""
    try:
        with urllib.request.urlopen(MAOS_STATE, timeout=2) as r:
            return bool(json.load(r).get("console"))
    except (OSError, ValueError):
        return False


def maos(host):
    """maOS on the Dock: the console links to the Dock's shell by itself; the
    TV shows maOS, nothing to start. True: it did (or did, then left)."""
    start = time.monotonic()
    while time.monotonic() - start < LINK_WAIT_S and tv() and console() == host:
        if maos_linked():
            print("maOS on the TV", flush=True)
            while tv() and console() == host:
                time.sleep(1)
            print("the console left", flush=True)
            return True
        time.sleep(1)
    return False


def show(host):
    if MAOS and maos(host):
        return
    if not SCRCPY_BIN:
        # No picture to stand in: wait for the network to go.
        print("the console does not link to maOS here, and scrcpy is not installed", flush=True)
        while tv() and console() == host:
            time.sleep(1)
        return
    # ADB from new: it would hang on last time's link.
    run("adb", "kill-server")
    subprocess.run(["adb", "start-server"], env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    device = f"{host}:5555"
    run("adb", "connect", device)
    if "package:" not in run("adb", "-s", device, "shell", "pm", "path", "com.maos.launcher"):
        print("the console does not answer", flush=True)
        return
    # 720p: at 1920x1200 the Pi drops a third of the pictures.
    mode("1280x720")
    print("on the TV", flush=True)
    p = subprocess.Popen(SCRCPY + ["-s", device], env=ENV, stdin=subprocess.DEVNULL)
    try:
        while p.poll() is None and tv() and console() == host:
            time.sleep(1)
    finally:
        p.terminate()
        try:
            p.wait(3)
        except subprocess.TimeoutExpired:   # it waits for a link that is gone
            p.kill()
            p.wait()
        run("adb", "disconnect", device)
        if tv():
            kiosk_mode()
        print("back to the kiosk", flush=True)


beacon = Beacon()
tv_is = tv_on.TvOn(f"{HOME}/dock/tv", home).start()
was = None
said = None
looked = 0.0
while True:
    now = tv()
    if now and not was:
        if was is False:
            tv_is.plugged()
        time.sleep(2)   # cage first sets the TV up its own way
        kiosk_mode()
    was = now
    host = console() if now else ""
    if host:
        beacon.set(False)
        show(host)
        continue
    if now and not linked():
        # Off, it does not call the console; but "Diffuser" there still works.
        on = tv_is.on()
        if on != said:
            print("the TV is on" if on else "the TV is off: not calling the console", flush=True)
            said = on
        beacon.set(on)
        if time.monotonic() - looked > LOOK_S:
            look()
            looked = time.monotonic()
    else:
        beacon.set(False)
        # No TV: leave the console's network, so it takes it down (Dock.java).
        if not now and linked():
            print("no TV: leaving the console's network", flush=True)
            run("nmcli", "connection", "down", "maos-direct")   # the home Wi-Fi may come back
    time.sleep(1)
