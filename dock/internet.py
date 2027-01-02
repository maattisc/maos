"""maOS on the Kubb: Internet without ads, with the controller (docs/KUBB.md, "Navigateur").

Debian's Firefox, full screen over maOS's page like the games, with uBlock
Origin and a small extension of ours (internet-*.js). The left stick is a mouse
(pointer.py), the right one scrolls; a text is written with maOS's own keyboard
(ui/js/keyboard.js), drawn by the extension over the page. Home closes it: the
pages open are there again the next time."""
import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

import pointer
import saves
import server

HERE = pathlib.Path(__file__).resolve().parent
FIREFOX = pathlib.Path("/usr/lib/firefox-esr/firefox-esr")
USER = pathlib.Path.home() / ".local/share/maos-internet"        # its own home: the pages open, the accounts
VERSION = "1.78.2"
URL = f"https://github.com/gorhill/uBlock/releases/download/{VERSION}/uBlock0_{VERSION}.firefox.signed.xpi"
SHA256 = "8e2ab7a53250b3543318fe5bf98c5017333296b5d24d6070add67142818d10fe"
BLOCKER, OURS = "uBlock0@raymondhill.net", "internet@maos.invalid"
START = "https://www.google.com/"
# What uBlock Origin has by itself, and: the French ads, the cookie notices, no site on the home network.
LISTS = ["user-filters", "ublock-filters", "ublock-badware", "ublock-privacy", "ublock-unbreak", "ublock-quick-fixes",
         "easylist", "easyprivacy", "urlhaus-1", "plowe-0", "FRA-0", "fanboy-cookiemonster", "ublock-cookies-easylist", "block-lan"]
PREFS = {
    "intl.locale.requested": "fr", "intl.accept_languages": "fr, fr-fr, en-us, en",
    # Read from the sofa; sent back to where it was.
    "layout.css.devPixelsPerPx": "1.5", "browser.startup.page": 3, "browser.startup.homepage": START,
    "browser.sessionstore.interval": 5000, "browser.sessionstore.max_resumed_crashes": -1,
    # Ours is not signed by Mozilla; both are put there by maOS.
    "xpinstall.signatures.required": False, "extensions.autoDisableScopes": 0, "extensions.startupScanScopes": 1,
    # No question nor welcome over the page.
    "browser.aboutwelcome.enabled": False, "browser.preonboarding.enabled": False, "browser.startup.homepage_override.mstone": "ignore",
    "browser.shell.checkDefaultBrowser": False, "browser.tabs.warnOnClose": False, "browser.warnOnQuit": False,
    "browser.translations.automaticallyPopup": False, "signon.rememberSignons": False, "browser.formfill.enable": False,
    "extensions.formautofill.addresses.enabled": False, "extensions.formautofill.creditCards.enabled": False,
    "privacy.popups.showBrowserMessage": False, "full-screen-api.warning.timeout": 0,
    "permissions.default.desktop-notification": 2, "permissions.default.geo": 2, "permissions.default.camera": 2,
    "permissions.default.microphone": 2, "permissions.default.xr": 2,
    "print.enabled": False,
    "datareporting.policy.dataSubmissionEnabled": False, "datareporting.healthreport.uploadEnabled": False,
    "toolkit.telemetry.reportingpolicy.firstRun": False, "app.normandy.enabled": False,
}
MANIFEST = {
    "manifest_version": 2, "name": "maOS", "version": "1.0",
    "browser_specific_settings": {"gecko": {"id": OURS}},
    "permissions": ["<all_urls>", "tabs", "webNavigation", "nativeMessaging", "downloads"],
    "background": {"scripts": ["internet-words.js", "internet-main.js"]},
    "content_scripts": [{"matches": ["<all_urls>"], "js": js, "all_frames": frames, "match_about_blank": True, "run_at": "document_start"}
                        for js, frames in ((["internet-page.js"], True), (["keyboard.js", "internet-keys.js"], False))]
    + [{"matches": ["*://www.google.com/*", "*://www.google.fr/*"], "js": ["internet-google.js"], "run_at": "document_start"}],
    "web_accessible_resources": ["internet.css"],
}
# A page of ours, where the keyboard can be when it cannot be over the one shown (a site not found).
BLANK = """<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>maOS</title><body style="background: #f4f5f8">
<script src="keyboard.js"></script><script src="internet-keys.js"></script></body></html>"""
FASTEST, SCROLL = 1700, 1500              # pixels a second, the stick all the way
TICK = 1 / 120
CROSS = ("up", "down", "left", "right")


def blocker():
    """uBlock Origin: its published release, downloaded once. Firefox keeps it up to date."""
    f = USER / "profile/extensions" / f"{BLOCKER}.xpi"
    if f.is_file():
        return
    sha = hashlib.sha256()
    f.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=USER, delete=False) as out:
        try:
            with server.ask(URL) as r:
                while part := r.read(1 << 20):
                    sha.update(part)
                    out.write(part)
            if sha.hexdigest() != SHA256:
                raise OSError("uBlock Origin is not the pinned one")
            os.replace(out.name, f)
        finally:
            pathlib.Path(out.name).unlink(missing_ok=True)


def dress(ui):
    """The keyboard's styles, for a place of its own in a page: maOS's sizes and colours (the :root ones), and its own."""
    css = [(ui / "css" / f"{n}.css").read_text(encoding="utf-8") for n in ("brand", "maos", "keyboard")]
    return "\n".join(rule for sheet in css[:2] for rule in re.findall(r"^:root.*?\}", sheet, re.S | re.M)) \
        .replace(':root[data-place="dock"]', ":host").replace(":root", ":host") + "\n" + css[2]


def settings(line, ui):
    """Its profile, and what Firefox reads in its home: the blocker's lists, the way to this shell."""
    profile = USER / "profile"
    (profile / "extensions").mkdir(parents=True, exist_ok=True)
    saves.write(profile / "user.js", "".join(f"user_pref({json.dumps(k)}, {json.dumps(v)});\n" for k, v in PREFS.items()).encode())
    with zipfile.ZipFile(USER / "ours.new", "w") as z:
        z.writestr("manifest.json", json.dumps(MANIFEST))
        z.writestr("internet.css", dress(ui))
        z.writestr("internet.html", BLANK)
        for f in (*(HERE / f"internet-{n}.js" for n in ("words", "main", "page", "keys", "google")), ui / "js/keyboard.js"):
            z.write(f, f.name)
    os.replace(USER / "ours.new", profile / "extensions" / f"{OURS}.xpi")
    fonts = USER / ".local/share/fonts"                              # maOS's, for the keyboard
    if not fonts.is_symlink():
        fonts.parent.mkdir(parents=True, exist_ok=True)
        fonts.symlink_to(pathlib.Path.home() / ".local/share/fonts")
    relay = USER / "relay.sh"
    saves.write(relay, f'#!/bin/sh\nexec "{sys.executable}" "{HERE / "internet.py"}" "{line}"\n'.encode())
    relay.chmod(0o700)
    for d in (".mozilla", ".config/mozilla"):
        for kind, name, more in (
                ("native-messaging-hosts", "maos", {"type": "stdio", "path": str(relay), "allowed_extensions": [OURS]}),
                ("managed-storage", BLOCKER, {"type": "storage", "data": {"toOverwrite": {"filterLists": LISTS}}})):
            (USER / d / kind).mkdir(parents=True, exist_ok=True)
            saves.write(USER / d / kind / f"{name}.json", json.dumps({"name": name, "description": "maOS", **more}).encode())


def relay(line):
    """Started by Firefox for our extension: its words to this shell, and back."""
    s = socket.socket(socket.AF_UNIX)
    s.connect(line)

    def back():
        while got := s.recv(65536):
            os.write(1, got)
        os._exit(0)
    threading.Thread(target=back, daemon=True).start()
    while got := os.read(0, 65536):
        s.sendall(got)


class Internet:
    """On the TV as a game is (maos-dock.py, Dock.game), without a save."""
    last = None

    def __init__(self, dock):
        self.dock = dock
        self.proc = self.line = self.mouse = None
        self.state = "loading"
        self.done = self.stopping = False
        self.sticks = (0, 0, 0, 0)
        self.open = threading.Event()     # Firefox is there, our extension with it
        self.typing = False               # the keyboard is there: the buttons are as in the menus
        self.held = set()                 # what the page was told is pressed
        self.frame = None                 # the games' pause picture: none
        self.tmp = None

    def tell(self, state, **more):
        print(f"internet: {state}", flush=True)
        self.state = state
        self.last = json.dumps(dict(state=state, name="Navigateur", program=True, **more))
        self.dock.to_pages("maosDockGame", [self.last])

    def playing(self):
        return self.state == "playing" and not self.typing

    def run(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="maos-internet-", dir=os.environ.get("XDG_RUNTIME_DIR")))
        try:
            self.tell("loading")
            if not FIREFOX.is_file():
                raise OSError("Firefox is not here")
            USER.mkdir(parents=True, exist_ok=True)
            settings(self.tmp / "line", self.dock.ui_dir)
            blocker()
            listen = socket.socket(socket.AF_UNIX)
            listen.bind(str(self.tmp / "line"))
            listen.listen(1)
            self.mouse = pointer.kept()
            if self.stopping:
                return self.tell("ended")
            # Without the session's bus it would not leave the service's group: it ends with maOS's shell.
            # Straight to cage, not through X11: there, each menu is a window for cage, which stops (0.2.0,
            # press_cursor_button) at a click after one that had the keyboard is hidden.
            env = dict(os.environ, HOME=str(USER), LANG="fr_FR.UTF-8", GDK_BACKEND="wayland", MOZ_ENABLE_WAYLAND="1",
                       DBUS_SESSION_BUS_ADDRESS="disabled:")
            self.proc = subprocess.Popen([FIREFOX, "--no-remote", "--profile", USER / "profile", "--kiosk"],
                                         env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            threading.Thread(target=self.hear, args=(listen,), daemon=True).start()
            threading.Thread(target=self.glide, daemon=True).start()
            for _ in range(200):
                if self.open.wait(.1) or self.proc.poll() is not None:
                    break
            if not self.stopping:
                self.mouse.place(.5, .5)
                self.tell("playing")
            if self.proc.wait() == 0 or self.stopping:
                self.tell("ended")
            else:
                self.tell("ended", error="Le navigateur s'est arrêté")
        except (OSError, struct.error) as e:
            print(f"internet: {e}", flush=True)
            self.tell("ended", error="Le navigateur ne peut pas démarrer")
        finally:
            self.done = True
            if self.mouse:
                try:
                    self.release()            # it stays plugged in (pointer.kept)
                except OSError:
                    pass
            shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------ The extension ----
    def hear(self, listen):
        try:
            self.line, _ = listen.accept()
            self.open.set()
            with self.line.makefile("rb") as f:
                while head := f.read(4):
                    m = json.loads(f.read(struct.unpack("=I", head)[0]))
                    if "typing" in m:
                        self.typing = m["typing"] is True
                        if self.typing:
                            self.release()
                    elif m.get("enter"):
                        self.mouse.press("enter")
        except (OSError, ValueError, struct.error) as e:
            print(f"internet: {e}", flush=True)
        finally:
            listen.close()

    def ask(self, **what):
        data = json.dumps(what).encode()
        try:
            if self.line:
                self.line.sendall(struct.pack("=I", len(data)) + data)
        except OSError:
            pass                          # it is closing

    # ------------------------------------------------------ The controller ----
    def glide(self):
        """The mouse and the page follow the sticks."""
        was = time.monotonic()
        while not self.done:
            lx, ly, rx, ry = self.sticks
            if self.typing or not (lx or ly or rx or ry):
                time.sleep(.01)
                was = time.monotonic()
                continue
            time.sleep(TICK)
            now = time.monotonic()
            dt, was = min(.05, now - was), now
            try:
                if lx or ly:
                    push = min(1, (lx * lx + ly * ly) ** .5 / 100)
                    self.mouse.move(lx / 100 * push * FASTEST * dt, ly / 100 * push * FASTEST * dt)
                if rx or ry:
                    self.mouse.scroll(*(v / 100 * abs(v) / 100 * SCROLL * dt / 5 for v in (rx, ry)))
            except OSError as e:
                print(f"internet: {e}", flush=True)
                return self.stop()

    def axes(self, _, lx, ly, rx, ry, *__):
        self.sticks = (lx, ly, rx, ry)

    def say(self, what, down):
        """The mouse's button or a key, for the page; let go only if it was pressed."""
        if down == (what in self.held):
            return
        (self.held.add if down else self.held.discard)(what)
        if what == "south":
            self.mouse.button(down)
        else:
            self.mouse.key(what, down)

    def release(self):
        for what in list(self.held):
            self.say(what, False)

    def word(self, w):
        """The menus' words, for the keyboard over the page."""
        if w == "home":
            self.pause()
        else:
            self.ask(word=w)

    def pad(self, _, button, pressed):
        try:
            if button == "south" or button in CROSS:
                # The left stick is said as the cross too.
                if not pressed or button == "south" or max(map(abs, self.sticks[:2])) < 30:
                    self.say(button, bool(pressed))
            elif pressed:
                what = {"east": {"back": True}, "north": {"address": True}, "west": {"edit": True}, "l1": {"turn": -1},
                        "r1": {"turn": 1}, "l2": {"zoom": -1}, "r2": {"zoom": 1}}.get(button)
                if what:
                    self.ask(**what)
        except OSError:
            self.stop()

    # -------------------------------------------------------------- The end ----
    def pause(self):
        """Home, or the Kubb going to sleep."""
        self.stop()

    def stop(self):
        self.stopping = True
        threading.Thread(target=self.end, daemon=True).start()

    def end(self):
        self.ask(close=True)              # by itself it keeps the pages open for the next time
        for how in (None, signal.SIGTERM, signal.SIGKILL):
            if self.proc is None or self.proc.poll() is not None:
                return
            if how:
                self.proc.send_signal(how)
            try:
                self.proc.wait(4)
            except subprocess.TimeoutExpired:
                continue

    def menu(self, _):
        return False


if __name__ == "__main__":
    relay(sys.argv[1])
