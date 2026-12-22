#!/usr/bin/env python3
"""maOS Dock (docs/DOCK.md, "The whole console on the TV"), Dock side.

Answers the console's question "is there a TV?" on port 8471, and when the
console's own Wi-Fi network appears (direct0, made by direct-on.sh), shows its
screen on the TV with its sound, over the web kiosk. When the network goes,
the kiosk comes back. Runs as the kiosk's user: console-on-tv.service.
"""
import glob
import os
import re
import socket
import subprocess
import threading
import time

PORT = 8471
LINK = "direct0"
HOME = os.path.expanduser("~")
ENV = dict(os.environ, XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}", WAYLAND_DISPLAY="wayland-0",
           SDL_VIDEO_DRIVER="wayland", SDL_AUDIO_DRIVER="alsa", ALSA_CARD="vc4hdmi")
# Constant bit rate and no regular key frame: bursts of 15 Mbit/s choked the
# Wi-Fi at each change of scene. The buffers hide what is left.
SCRCPY = [f"{HOME}/.local/bin/scrcpy", "--max-size", "1024", "--max-fps", "60",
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
    plugged = any(open(f).read().strip() == "connected" for f in glob.glob("/sys/class/drm/card*-HDMI-*/status"))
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
    try:
        return open(f"/sys/class/net/{LINK}/carrier").read().strip() == "1"
    except OSError:   # the interface is down
        return False


def console():
    """The console's address on the direct link, "" without it."""
    # The carrier first: the address stays 15 s after the network is gone.
    if not linked():
        return ""
    if " inet " not in run("ip", "-4", "addr", "show", LINK):
        return ""
    m = re.search(r"dhcp_server_identifier = ([0-9.]+)", run("nmcli", "-g", "DHCP4.OPTION", "device", "show", LINK))
    return m.group(1) if m else ""


def answer():
    s = socket.create_server(("::", PORT), family=socket.AF_INET6, dualstack_ipv6=True)
    looked = 0
    while True:
        c, _ = s.accept()
        there = tv()
        try:
            c.settimeout(2)
            c.sendall(b"tv\n" if there else b"no\n")
        except OSError:
            pass
        finally:
            c.close()
        # The console is awake: look for its network now. By itself
        # NetworkManager looks only every 2 minutes after a while.
        if there and not linked() and time.monotonic() - looked > 4:
            looked = time.monotonic()
            run("nmcli", "device", "wifi", "rescan", "ifname", LINK)


def show(host):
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


threading.Thread(target=answer, daemon=True).start()
was = False
while True:
    now = tv()
    if now and not was:
        time.sleep(2)   # cage first sets the TV up its own way
        kiosk_mode()
    was = now
    host = console() if now else ""
    if host:
        show(host)
    time.sleep(1)
