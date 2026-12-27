"""The Kubb switched off, asleep and awake as a console (docs/KUBB.md).

Its button, maOS's own buttons and any other way go through logind, which
waits for whoever asked it to (a "delay" lock): maOS stops the game behind its
menu, its save goes to the disk and the server, then the machine sleeps; before
it goes off, the game ends properly. What the system allows is set once, by
tools/dock/power.sh.

And what makes it come back by itself: a TV page that is gone is started
again, a TV picture in another mode is put back, and systemd hears every 20 s
that this shell answers."""
import json
import os
import pathlib
import re
import signal
import socket
import subprocess
import threading
import time
import urllib.request

LOGIN = ("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager")
ACTIONS = {"screen": "Suspend", "reboot": "Reboot", "off": "PowerOff"}
PAGE_GONE_S = 90
PICTURE_S = 5
WAKE_S = 2
SEND_S = 7                 # a save on its way to the server, waited for before sleep and off (logind waits 20)
KIOSK = re.compile(rb"/chromium\0.*--kiosk\0")


def call(method, *args):
    """logind's answer, or None."""
    try:
        r = subprocess.run(["busctl", "call", *LOGIN, method, *args], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def until(what, seconds):
    end = time.monotonic() + seconds
    while not what() and time.monotonic() < end:
        time.sleep(0.05)
    return bool(what())


class Power:
    def __init__(self, dock):
        self.dock = dock
        self.held = None
        self.can, self.asked = {}, 0.0
        self.drawing = threading.Lock()          # one at a time changes the TV's mode

    def start(self, port):
        for work in (self.listen, self.watch_page, self.watch_picture, lambda: self.answer(port)):
            threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------ The interface ----
    def options(self):
        if not self.can or time.monotonic() - self.asked > 60:
            self.can = {k: call("Can" + m) == 's "yes"' for k, m in ACTIONS.items()}
            self.asked = time.monotonic()
        return self.can

    def ask(self, what):
        if not self.options().get(what):
            return False
        # After this answer: the page asked by a request that waits.
        threading.Timer(0.3, call, [ACTIONS[what], "b", "false"]).start()
        return True

    # ---------------------------------------------------------- The system ----
    def hold(self):
        """logind waits for this process before it sleeps or goes off."""
        self.release()
        self.held = subprocess.Popen(["systemd-inhibit", "--what=sleep:shutdown", "--mode=delay", "--who=maOS",
                                      "--why=the game's save", "cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)

    def release(self):
        held, self.held = self.held, None
        if held:
            held.stdin.close()
            held.wait(5)

    def listen(self):
        while True:
            try:
                self.hold()
                p = subprocess.Popen(["dbus-monitor", "--system", f"type='signal',sender='{LOGIN[0]}',interface='{LOGIN[2]}'"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                self.hear(p.stdout)
                p.wait()
            except (OSError, subprocess.TimeoutExpired) as e:
                print(f"power: {e}", flush=True)
            time.sleep(10)

    def hear(self, lines):
        member = ""
        for line in lines:
            m = re.search(r"member=(\w+)", line)
            if m:
                member = m.group(1)
                continue
            begins = line.strip() == "boolean true"
            if member == "PrepareForSleep":
                self.sleep() if begins else self.wake()
            elif member == "PrepareForShutdown" and begins:
                print("power: off", flush=True)
                self.finish()
                self.release()
            member = ""

    def sleep(self):
        print("power: asleep", flush=True)
        try:
            self.rest()
        finally:
            self.release()

    def wake(self):
        print("power: awake", flush=True)
        self.dock.to_pages("maosScreenOn", [])
        self.hold()
        threading.Timer(WAKE_S, self.renew).start()
        threading.Timer(8, self.dock.local.server.backup).start()       # the network is back by then

    # -------------------------------------------------------------- A game ----
    def rest(self):
        """The game still, behind its menu; its save written and sent."""
        self.dock.to_pages("maosScreenOff", [])
        game = self.dock.game
        if game and not game.done:
            game.pause()
            until(lambda: game.done or game.state == "paused", 3)
            if hasattr(game, "send"):
                game.send("save")                # what the player had not written yet
                time.sleep(0.3)
            elif game.state == "paused":
                try:
                    game.save()                  # Dolphin's card, not looked at since
                except OSError as e:
                    print(f"game: save: {e}", flush=True)
        self.sent()

    def finish(self):
        """The game ends as from its menu, its save written and sent."""
        game = self.dock.game
        if game and not game.done:
            game.stop()
            until(lambda: game.done, 11)
            time.sleep(0.1)
        self.sent()

    def sent(self):
        t = self.dock.local.server.backup()      # after the one that may be going on
        if t:
            t.join(SEND_S)

    # ------------------------------------------------------------ By itself ----
    def picture(self, again=False):
        """The TV's mode, as kiosk.sh chose it: a screen back from sleep, or
        plugged in again, comes in the one it prefers (4K, black on some).
        What it shows when that is wrong, else None."""
        try:
            r = subprocess.run(["wlr-randr"], capture_output=True, text=True, timeout=5)
            want = pathlib.Path.home() / "dock/mode"
            want = want.read_text().strip() if want.is_file() else "1920x1080"
            now = re.search(r"^ +(\d+x\d+) px.*\bcurrent\)", r.stdout, re.M)
            if again or "Enabled: no" in r.stdout:
                name = r.stdout.split()[0]
                if again:
                    subprocess.run(["wlr-randr", "--output", name, "--off"], capture_output=True, timeout=5)
                    time.sleep(1)
                subprocess.run(["wlr-randr", "--output", name, "--on", "--mode", want], capture_output=True, timeout=5)
                return "off"
            if not now or now[1] == want.split("@")[0] or not re.search(rf"^ +{want.split('@')[0]} px", r.stdout, re.M):
                return None
            subprocess.run(["wlr-randr", "--output", r.stdout.split()[0], "--mode", want], capture_output=True, timeout=5)
            return now[1]
        except (OSError, IndexError, subprocess.TimeoutExpired):
            return None

    def renew(self):
        """After sleep the link to the TV can stay black although all says it
        is on: the output goes off and on again."""
        with self.drawing:
            print(f"picture: renewed after sleep ({self.picture(again=True) or 'no screen'})", flush=True)

    def watch_picture(self):
        tries = 0
        while True:
            with self.drawing:
                wrong = self.picture()
            tries = tries + 1 if wrong else 0
            if wrong and tries <= 3:
                print(f"picture: {wrong}, put back", flush=True)
            # A TV that refuses it is not asked every few seconds.
            time.sleep(PICTURE_S if tries < 3 else 60)

    def kiosk(self):
        """The TV's browser: its process, if it runs."""
        for d in os.listdir("/proc"):
            if d.isdigit():
                try:
                    with open(f"/proc/{d}/cmdline", "rb") as f:
                        if KIOSK.search(f.read()):
                            return int(d)
                except OSError:
                    pass
        return None

    def watch_page(self):
        """The browser is there but not its page (it crashed): session.sh starts another."""
        seen, before = time.monotonic(), None
        while True:
            time.sleep(5)
            pid = self.kiosk()
            if self.dock.pages or self.dock.ui_dir is None or pid is None or pid != before:
                seen, before = time.monotonic(), pid
            elif time.monotonic() - seen > PAGE_GONE_S:
                print("page: gone, the TV's browser starts again", flush=True)
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
                before = None

    def answer(self, port):
        """systemd starts this shell again when it no longer answers (WatchdogSec)."""
        where = os.environ.get("NOTIFY_SOCKET")
        if not where or not os.environ.get("WATCHDOG_USEC"):
            return
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect("\0" + where[1:] if where[0] == "@" else where)
            while True:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/state", timeout=10) as r:
                        json.loads(r.read())
                    s.send(b"WATCHDOG=1")
                except (OSError, ValueError) as e:
                    print(f"page: no answer: {e}", flush=True)
                time.sleep(20)
