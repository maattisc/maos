#!/usr/bin/env python3
"""maOS on the Dock: the Dock's shell (docs/DOCKED.md). Python 3, standard
library only, like the server.

  python3 dock/maos-dock.py --key-file ~/dock/link.key [--link 0.0.0.0:8472] [--page 8480]

The console comes to the Dock over the direct link (docs/DOCK.md): it
connects to --link, both prove they hold the key shared at pairing, and the
console gives the Dock its interface. The Dock's kiosk (Chromium) shows that
interface from http://127.0.0.1:<page>/, where this shell offers it the same
bridge as the console's Android shell (docs/BRIDGE.md, read here as
dock/bridge.json):

- the console's methods are asked of the console, the same way for all;
- the screen's are answered here;
- the hand's (Miracast, brightness, power...) get a still answer;
- the console's events (and the controller's) are passed to the page.

The Dock keeps nothing of the console that comes: its interface, storage and
files (covers, pictures) stay in memory, and are gone when it leaves.

While none is there, the Dock is a console itself (local.py, step 4 of
docs/PLAN-DEUX-CONSOLES.md): its own profiles, games and saves, in step with
the family's server. ~/dock/dock-only (an empty file) puts it back as before:
a screen that waits for the console.

The link: one JSON object per line, both ways.
  Dock:    {"t": "hello", "v": 1, "nonce": n1, "shell": "0.5.12"}
  console: {"t": "hello", "v": 1, "nonce": n2, "proof": HMAC(key, "console n1 n2")}
  Dock:    {"t": "ok", "proof": HMAC(key, "dock n1 n2")}   (or "refused", with "why")
  console: {"t": "ui", "version": "...", "zip": base64}      its interface
  Dock:    {"t": "call", "id": i, "method": m, "args": [...]} -> {"t": "answer", "id": i, "value": v}
  Dock:    {"t": "file", "id": i, "path": "art/x.png"}       -> {"t": "answer", "id": i, "data": base64 or null, "type": mime}
  Dock:    {"t": "pad", "mode": "" | "menu" | "game"}        which buttons the console sends
  console: {"t": "event", "name": "maosPad", "args": ["up"]}
A game on the TV (playGame; docs/DOCKED.md, "Games on the Dock"):
  Dock:    {"t": "read", "id": i, "kind": "core" | "rom" | "srm" | "state",
            "core", "rom", "profile", "offset", "length"}
           -> {"t": "answer", "id": i, "data": base64 or null, "size": whole, "sha256": (a core's)}
  Dock:    {"t": "read", "id": i, "kind": "app", "app": id, "path": "web path",
            "offset", "length"}                               -> the same, with "type": mime
  Dock:    {"t": "put", "id": i, "kind": "srm" | "state", "core", "rom", "profile", "data": base64}
           -> {"t": "answer", "id": i, "value": true}

The console updates the Dock (docs/DOCKED.md, "The Dock updated by the
console"): when its own copy of this shell is newer, its hello says
"update": true and, once both have proved the key (whatever the link's
version), instead of the interface:
  console: {"t": "shell", "version": "...", "zip": base64, "sha256": hex}
  Dock:    {"t": "updated"} (or "refused"); this shell then starts again,
           new (its service: Restart=always), and the console comes back.
This part never changes, so that any Dock can be brought up to date.
"""
import argparse
import base64
import hashlib
import hmac
import io
import json
import mimetypes
import os
import pathlib
import queue
import re
import secrets
import subprocess
import shutil
import signal
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bluetooth                          # these, beside this file
import dolphin
import local
import pads
import power
import saves
import updates

HERE = pathlib.Path(__file__).resolve().parent
VERSION = "0.6.4"          # this shell, shown next to the interface's version
RESTART = 3                # the exit code after an update: the service starts it again
# What an update may hold: this folder's own files, nothing else.
SHELL_FILE = re.compile(r"^[a-z0-9][a-z0-9.-]*\.(py|js|json|service)$")
LINK_VERSION = 1           # the link's messages; the console says the same or is refused
CALL_S = 3                 # a call the console does not answer in time gets null
MAX_LINE = 64 << 20        # the interface comes in one line
CHUNK = 1 << 20            # a game comes from the console a megabyte at a time
# Cores are no family's: kept on the Dock, by their SHA-256 (the console gives them once).
CORES = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "maos-dock" / "cores"
SAFE = re.compile(r"^[A-Za-z0-9_.()\[\] -]+$")   # Games.safeName on the console
BUTTON = re.compile(r"^[a-z0-9]{1,8}$")
APP_FILE = 64 << 20                       # an app's file at most (AppPackages.MAX_WEB_FILE)
APP_CACHE = 64 << 20                      # an app's small files kept while the console is here
BRIDGE = json.loads((HERE / "bridge.json").read_text(encoding="utf-8"))

# The hand's methods: what the console says when it has none of it.
HAND = {
    "setBrightness": None,
    "getSystemBrightness": 1.0,
    "getCastDisplay": "",
    "openCast": False,
    "castScan": False,
    "castConnect": False,
    "stopCast": False,
    "powerOptions": json.dumps({"screen": False, "reboot": False, "off": False}),
    "pauseKiosk": None,
    "resumeKiosk": None,
    "isDocked": False,
    "joinDock": None,
}


def run_quiet(args):
    """What a small command answers; None when it fails or is not here."""
    try:
        r = subprocess.run(args, timeout=3, check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def runtime():
    """Where what is only for now goes: the session's folder in memory, else the system's."""
    d = os.environ.get("XDG_RUNTIME_DIR")
    return d if d and os.path.isdir(d) else None


def proof(key, who, n1, n2):
    return hmac.new(key, f"{who} {n1} {n2}".encode(), hashlib.sha256).hexdigest()


class Console:
    """The console on the link, once it proved it holds the key."""
    local = False

    def __init__(self, dock, sock, reader):
        self.dock, self.sock, self.reader = dock, sock, reader
        self.lock = threading.Lock()
        self.waiting = {}            # id -> [threading.Event, answer]
        self.times = []              # the last calls' times (ms)
        self.next = 0
        self.open = True

    def send(self, msg):
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        with self.lock:
            self.sock.sendall(data)

    def ask(self, msg, timeout=CALL_S):
        """Sends a call or a file request and waits for its answer (None after timeout)."""
        with self.lock:
            self.next += 1
            i = self.next
            slot = self.waiting[i] = [threading.Event(), None]
        msg["id"] = i
        try:
            if not self.open:                    # it left: a closed link may still take a message, for no one
                raise OSError("the console left")
            self.send(msg)
        except OSError:
            self.waiting.pop(i, None)
            return None
        slot[0].wait(timeout)
        self.waiting.pop(i, None)
        return slot[1]

    def call(self, method, args):
        t = time.monotonic()
        # The storage goes through the console's page, which has 3 s of its own.
        answer = self.ask({"t": "call", "method": method, "args": args}, 2 * CALL_S if method == "getStorage" else CALL_S)
        if answer is not None:                   # a call's time, for /state (docs/KUBB.md)
            ms = (time.monotonic() - t) * 1000
            self.times = (self.times + [ms])[-200:]
        return None if answer is None else answer.get("value")

    def timing(self):
        t = sorted(self.times)
        if not t:
            return None
        return {"calls": len(t), "median_ms": round(t[len(t) // 2], 1), "slowest_ms": round(t[-1], 1)}

    def file(self, path):
        answer = self.ask({"t": "file", "path": path}, timeout=10)
        if not answer or answer.get("data") is None:
            return None
        return answer.get("type") or "application/octet-stream", base64.b64decode(answer["data"])

    def read(self, kind, core, rom, profile, progress=None):
        """One of the game's files from the console, a megabyte at a time; None: it has none."""
        got = self.chunks({"kind": kind, "core": core, "rom": rom, "profile": profile}, progress)
        return got and got[:2]

    def app_file(self, app, path):
        """A file of an app carried in its package: (type, bytes), or None."""
        got = self.chunks({"kind": "app", "app": app, "path": path}, limit=APP_FILE)
        return got and (got[2] or "application/octet-stream", got[0])

    def chunks(self, what, progress=None, limit=None):
        out, offset, size, sha, ctype = bytearray(), 0, None, None, None
        while size is None or offset < size:
            answer = self.ask({"t": "read", **what, "offset": offset, "length": CHUNK}, timeout=60)
            if answer is None:
                raise OSError("the console did not answer")
            if answer.get("error"):                       # not the same as having none
                raise OSError("the console could not read it")
            if answer.get("data") is None:
                return None
            size, sha = int(answer.get("size") or 0), sha or answer.get("sha256")
            ctype = ctype or answer.get("type")
            if limit and size > limit:
                return None
            piece = base64.b64decode(answer["data"])
            if not piece and offset < size:
                raise OSError("the console stopped giving the file")
            out += piece
            offset += len(piece)
            if progress:
                progress(offset, size)
        return bytes(out), sha, ctype

    def piece(self, kind, core, rom, profile, offset):
        """A megabyte of one of the game's files, and the file's size; None: it has none."""
        got = self.ask({"t": "read", "kind": kind, "core": core, "rom": rom, "profile": profile,
                        "offset": offset, "length": CHUNK}, timeout=60)
        if got is None or got.get("error"):
            raise OSError("the console did not answer")
        return None if got.get("data") is None else (base64.b64decode(got["data"]), int(got.get("size") or 0))

    def put(self, kind, core, rom, profile, data):
        answer = self.ask({"t": "put", "kind": kind, "core": core, "rom": rom, "profile": profile,
                           "data": base64.b64encode(data).decode()}, timeout=60)
        return bool(answer and answer.get("value"))

    def run(self):
        """Reads the console's messages until it leaves."""
        try:
            for line in self.reader:
                msg = json.loads(line)
                t = msg.get("t")
                if t == "answer":
                    slot = self.waiting.get(msg.get("id"))
                    if slot:
                        slot[1] = msg
                        slot[0].set()
                elif t == "event":
                    name, args = msg.get("name", ""), msg.get("args") or []
                    args = self.dock.pads.from_console(name, args)
                    if args is not None:
                        self.dock.console_event(name, args)
                elif t == "ui":
                    self.dock.take_ui(msg.get("version", ""), base64.b64decode(msg.get("zip", "")))
        except (OSError, ValueError) as e:
            print(f"link: {e}", flush=True)
        finally:
            self.open = False
            for slot in list(self.waiting.values()):
                slot[0].set()
            try:
                self.sock.shutdown(socket.SHUT_RDWR)      # at once: the reader still holds it open
            except OSError:
                pass
            self.sock.close()
            self.dock.console_gone(self)


class Dock:
    def __init__(self, key, alone=False):
        self.key = key
        self.page_key = secrets.token_hex(16)    # the maOS page's only (window.maosKey)
        self.run = secrets.token_hex(4)          # this start: a page of the one before has an old key
        self.console = None
        self.ui_dir = None                       # the console's interface, unpacked
        self.ui_tmp = None                       # the folder that holds it
        self.ui_version = ""
        self.game = None                         # the game on the TV, if any
        self.files = {}                          # the console's files asked by the page
        self.files_size = 0                      # of the apps' files kept
        self.power = power.Power(self)
        self.pages = []                          # one queue per open page (its events)
        self.volume = 50
        self.volume_at = -9.0                    # when it was last looked at
        self.app_pad = ""                        # the open app's controller ("game": every button)
        self.pads = pads.Pads(self)              # the controllers linked to the Dock itself
        self.bluetooth = bluetooth.Bluetooth(lambda state: self.to_pages("maosControllerEvent", [json.dumps({"state": state})]))
        self.lock = threading.Lock()
        self.local = self.updates = None
        if alone:                                # a console itself, while no other is here
            self.updates = updates.Updates(local.HOME, VERSION, lambda name, value: self.from_local(name, [json.dumps(value)]),
                                           self.in_use, lambda: os._exit(RESTART), self.reload_local)
            self.local = local.Local(self.from_local, self.reload_local, self.updates)
            self.app_open = False
            self.at_home()

    # ------------------------------------------------------ Its own console ----
    def at_home(self):
        """No console here: the Dock's own."""
        self.console, self.ui_dir, self.ui_tmp, self.ui_version = self.local, None, None, ""
        if self.updates:
            self.ui_dir, self.ui_version = self.updates.ui_dir(), self.updates.ui_version()
        self.files, self.files_size = {}, 0
        self.app_pad = ""

    def from_local(self, name, args):
        if self.console is self.local:
            self.to_pages(name, args)

    def reload_local(self):
        with self.lock:
            if self.console is not self.local:
                return
            self.at_home()
        self.to_pages("__reload", [])

    def in_use(self):
        """Something its restart would cut short."""
        return bool(self.game and not self.game.done) or self.console is not self.local or self.app_open or bool(self.local.server.running)

    # ---------------------------------------------------------- The link ----
    def serve_link(self, host, port):
        srv = socket.create_server((host, port), reuse_port=False)
        print(f"link: waiting for the console on {host}:{port}", flush=True)
        while True:
            sock, peer = srv.accept()
            threading.Thread(target=self.meet, args=(sock, peer), daemon=True).start()

    def meet(self, sock, peer):
        """Both sides prove they hold the key; then the console is the one."""
        try:
            sock.settimeout(5)
            reader = sock.makefile("rb")
            n1 = secrets.token_hex(16)
            sock.sendall((json.dumps({"t": "hello", "v": LINK_VERSION, "nonce": n1, "shell": VERSION}) + "\n").encode())
            hello = json.loads(reader.readline(MAX_LINE))
            n2 = str(hello.get("nonce", ""))
            if hello.get("t") != "hello" or not n2:
                raise ValueError("no hello")
            if not hmac.compare_digest(str(hello.get("proof", "")), proof(self.key, "console", n1, n2)):
                raise ValueError("wrong key")
            if hello.get("update") is True and self.game and not self.game.done:
                raise ValueError("a game is on: its update waits")
            if self.game and not self.game.done and self.game.console.local:
                raise ValueError("a game of the Dock's own is on")
            if hello.get("update") is True:
                return self.update(sock, reader, proof(self.key, "dock", n1, n2), peer)
            if hello.get("v") != LINK_VERSION:
                sock.sendall((json.dumps({"t": "refused", "why": "version", "dock": LINK_VERSION}) + "\n").encode())
                raise ValueError(f"link version {hello.get('v')}, this Dock speaks {LINK_VERSION}")
            sock.sendall((json.dumps({"t": "ok", "proof": proof(self.key, "dock", n1, n2)}) + "\n").encode())
            sock.settimeout(None)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except (OSError, ValueError) as e:
            print(f"link: {peer[0]} refused ({e})", flush=True)
            sock.close()
            return
        console = Console(self, sock, reader)
        with self.lock:
            old, self.console = self.console, console
        if old and not old.local:
            old.sock.close()
        print(f"link: the console is here ({peer[0]})", flush=True)
        console.run()

    def update(self, sock, reader, mine, peer):
        """The console brings a newer shell: its files replace these, then a new start."""
        sock.settimeout(30)
        sock.sendall((json.dumps({"t": "ok", "proof": mine}) + "\n").encode())
        msg = json.loads(reader.readline(MAX_LINE))
        try:
            if msg.get("t") != "shell":
                raise ValueError("no shell")
            data = base64.b64decode(msg.get("zip", ""))
            if hashlib.sha256(data).hexdigest() != msg.get("sha256"):
                raise ValueError("damaged on the way")
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = z.namelist()
                if "maos-dock.py" not in names or not all(SHELL_FILE.match(n) for n in names):
                    raise ValueError("not a Dock's shell")
                files = {n: z.read(n) for n in names}
            compile(files["maos-dock.py"], "maos-dock.py", "exec")   # never a broken one
            for name, body in files.items():               # one file at a time, each whole
                tmp = HERE / (name + ".new")
                tmp.write_bytes(body)
                os.replace(tmp, HERE / name)
        except (OSError, ValueError, SyntaxError, zipfile.BadZipFile) as e:
            sock.sendall((json.dumps({"t": "refused", "why": str(e)}) + "\n").encode())
            sock.close()
            print(f"update: refused ({e})", flush=True)
            return
        sock.sendall((json.dumps({"t": "updated"}) + "\n").encode())
        sock.close()
        print(f"update: shell {msg.get('version')} from the console ({peer[0]}), starting again", flush=True)
        os._exit(RESTART)

    def take_ui(self, version, data):
        """The console's interface: unpacked in memory's place (a temporary folder)."""
        d = pathlib.Path(tempfile.mkdtemp(prefix="maos-ui-", dir=runtime()))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                target = (d / name).resolve()
                if d.resolve() not in target.parents and target != d.resolve():
                    raise ValueError(f"bad path in the interface: {name}")
            z.extractall(d)
        root = d / "ui" if (d / "ui" / "index.html").is_file() else d
        with self.lock:
            old, self.ui_tmp, self.ui_dir, self.ui_version = self.ui_tmp, d, root, version
            self.files, self.files_size = {}, 0
        if old:
            shutil.rmtree(old, ignore_errors=True)
        print(f"interface {version} from the console", flush=True)
        self.app_pad = ""
        self.count_pads()
        game = self.game
        if isinstance(game, dolphin.Dolphin) and not game.done:
            game.back(self.console)
        else:
            threading.Thread(target=self.discs, args=(self.console,), daemon=True).start()
        self.to_pages("__reload", [])

    def console_gone(self, console):
        with self.lock:
            if self.console is not console:
                return
            old = self.ui_tmp
            self.at_home()
        if old:
            shutil.rmtree(old, ignore_errors=True)
        print("link: the console left", flush=True)
        self.pads.count([])
        game = self.game
        if isinstance(game, dolphin.Dolphin):
            game.left()                          # the Dock's own controllers go on
        elif game:
            game.stop()                          # its saves can only go back to the console
        self.to_pages("__reload", [])

    def own(self):
        """The Dock's own console starts."""
        try:
            dolphin.recover(None, self.local)    # a game of its own cut short
        except (OSError, ValueError) as e:
            print(f"game: dolphin: {e}", flush=True)
        self.local.start()
        self.updates.start()
        threading.Timer(20, self.updates.started).start()

    def discs(self, console):
        """The GameCube's saves and copies, in step with the console."""
        try:
            dolphin.recover(None, self.local)
            saves.settle(console)
            games = json.loads(console.call("listGames", []) or "null")
            if isinstance(games, list):
                dolphin.tidy({g.get("file") for g in games})
        except (OSError, ValueError, AttributeError) as e:
            print(f"game: dolphin: {e}", flush=True)

    def in_game(self):
        """A game, or an app that took the controller, has every button."""
        game = self.game
        if game and not game.done:
            return game.playing()
        return self.app_pad == "game"

    def console_pads(self):
        """The console's controllers (Pads.list): [{"id", "name", "own"}]; None: it did not answer."""
        console = self.console
        try:
            got = json.loads(console.call("listPads", []) or "null") if console else None
        except (ValueError, TypeError, OSError):
            got = None
        return got if isinstance(got, list) else None

    def recount(self):
        """No answer is not "no controller": those known stay."""
        got = self.console_pads()
        if got is not None:
            self.pads.count(got)

    def count_pads(self):
        """The console's are the first players (asked apart: its answer comes by the thread that asks)."""
        threading.Thread(target=self.recount, daemon=True).start()

    def console_event(self, name, args):
        if name == "maosControllerEvent":
            self.count_pads()
        # A game on the TV has the controller: its buttons go to the player,
        # Home opens the pause menu (as on the console).
        game = self.game
        if game and game.playing():
            if name == "maosAppPad" and len(args) == 3:
                game.pad(args[0], args[1], args[2])
                return
            if name == "maosAppAxes" and len(args) == 7:
                game.axes(*args)
                return
            if name == "maosPad":
                if args and args[0] == "home":
                    game.pause()
                return
        # Only the console's own events and its controller's; never its screen's.
        if BRIDGE["events"].get(name) in ("console", "buttons"):
            self.to_pages(name, args)

    # ---------------------------------------------------------- The page ----
    def to_pages(self, name, args):
        for q in list(self.pages):
            q.put({"name": name, "args": args})

    def bridge(self, method, args):
        """One bridge call from the page, already checked (its key)."""
        info = BRIDGE["methods"].get(method)
        if info is None:
            raise KeyError(method)
        here = getattr(self, "screen_" + method, None)
        if here is not None:
            return here(*(args[1:] if info["key"] else args))
        if info["kind"] == "hand":
            return HAND.get(method)
        if info["kind"] == "console":
            console = self.console
            if console is None:
                return None
            # The console puts its own key in place of the page's.
            return console.call(method, [""] + list(args[1:]) if info["key"] else list(args))
        return None

    # The screen's methods (docs/BRIDGE.md, kind "screen").
    def screen_getPlace(self):
        return "dock"

    def screen_getShellVersion(self):
        return "Dock " + VERSION

    def screen_ready(self):
        if self.updates and self.console is self.local:
            self.updates.ready()

    def screen_isAlone(self):
        """The Dock is the console here, none came: its own settings show."""
        return self.console is not None and self.console.local

    def screen_linkServer(self, address):
        """The family's server, its address typed on the TV; the rest comes as maosServerEvent."""
        if self.console is None or not self.console.local or not isinstance(address, str):
            return False
        self.local.server.link(address)
        return True

    def screen_restartUi(self):
        if self.console is self.local and self.local:
            return self.reload_local()
        self.to_pages("__reload", [])

    def screen_getVolume(self):
        """The TV's sound as it is (Paramètres asks three times a second: looked at every two)."""
        if time.monotonic() - self.volume_at > 2:
            self.volume_at = time.monotonic()
            out = run_quiet(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])
            got = re.search(r"Volume: ([0-9.]+)", out or "")
            if got:
                self.volume = max(0, min(100, round(float(got.group(1)) * 100)))
        return self.volume

    def screen_setVolume(self, percent):
        """By PipeWire (the Kubb), else by ALSA's mixer (a Dock without it)."""
        self.volume = max(0, min(100, int(percent)))
        self.volume_at = time.monotonic()
        if run_quiet(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{self.volume / 100:.2f}"]) is None:
            run_quiet(["amixer", "-q", "sset", "PCM", f"{self.volume}%"])
        self.to_pages("maosVolumeEvent", [self.volume])
        return True

    def screen_setAppOpen(self, is_open):
        self.app_open = bool(is_open)

    def screen_listControllers(self):
        """Everyone connected, in the order of the players; pairing is the Dock's."""
        self.recount()
        players, more = self.pads.players(), self.bluetooth.list()
        # Linked by Bluetooth is not enough: "ready" once its buttons are read here.
        ready = {p.address for _, _, p in self.pads.own()}
        for p in more["paired"]:
            p["ready"] = p["address"].upper() in ready
        return json.dumps({"connected": [p["name"] for p in players], "players": players, **more})

    def screen_searchControllers(self):
        return self.bluetooth.search()

    def screen_pairController(self, address):
        return self.bluetooth.pair(address)

    def screen_disconnectController(self, address):
        return self.bluetooth.disconnect(address)

    def screen_forgetController(self, address):
        done = self.bluetooth.forget(address)
        if done:
            self.pads.forget(address)
        return done

    def screen_movePlayer(self, player):
        return self.pads.move(player)

    def screen_setAppPad(self, mode):
        self.app_pad = mode or ""
        console = self.console
        if console:
            try:
                console.send({"t": "pad", "mode": mode or ""})
            except OSError:
                pass

    def screen_launchGame(self, core, rom, profile):
        return self.screen_playGame(core, rom, profile, None)

    def screen_playGame(self, core, rom, profile, name):
        console = self.console
        if console is None or not all(isinstance(x, str) and SAFE.match(x) and ".." not in x for x in (core, rom, profile)):
            return "no-rom"
        self.recount()                           # who is there, before the seats are kept
        with self.lock:
            if self.game and not self.game.done:
                return "ok"                      # one game at a time: that one goes on
            name = name or rom.rsplit(".", 1)[0]
            if core == "dolphin":                # a GameCube disc
                self.game = dolphin.Dolphin(self, console, rom, profile, name)
            else:
                self.game = Game(self, console, core, rom, profile, name)
        threading.Thread(target=self.play, args=(self.game,), daemon=True).start()
        return "ok"

    def play(self, game):
        """The game, from its save made the newest to its last one sent."""
        console = game.console
        if not console.local:
            return game.run()
        choice = console.before_game(game.profile, game.rom)
        if choice:                               # two consoles moved on: the page asks which one
            game.done = True
            return self.to_pages("maosSaveChoice", [json.dumps(choice)])
        try:
            game.run()
        finally:
            console.after_game()

    def screen_powerOptions(self):
        """Only as a console of its own: with another here, that one's buttons."""
        return json.dumps(self.power.options() if self.screen_isAlone() else dict.fromkeys(power.ACTIONS, False))

    def screen_power(self, what):
        return self.screen_isAlone() and self.power.ask(what)

    def screen_gameMenu(self, action):
        game = self.game
        return bool(game and game.menu(action))


FROZEN_S = 6


class Game:
    """One game on the TV: its pieces from the console, maos-play.py, its saves back.

    Nothing of it stays on the Dock (rule 2): the game and its saves are in a
    temporary folder in memory, gone at the end; only the core is kept, which
    is nobody's. Every save the player writes goes back to the console at
    once (rule 3: the console's is the one)."""

    def __init__(self, dock, console, core, rom, profile, name):
        self.dock, self.console = dock, console
        self.core, self.rom, self.profile, self.name = core, rom, profile, name
        self.base = rom.rsplit(".", 1)[0] if "." in rom else rom
        self.proc = None
        self.state = "loading"
        self.done = False
        self.has_state = False
        self.logged = None
        self.stopping = False
        self.frozen = False
        self.tmp = None
        self.marks = {}                   # the console's saves, by their marks
        self.frame = None                 # the picture behind the pause menu (BMP)
        self.frames = 0

    def tell(self, state, **more):
        if state != self.logged:                          # what happened, for the journal (docs/KUBB.md, row 4)
            self.logged = state
            print(f"game: {self.core} {state}", flush=True)
        self.state = state
        self.dock.to_pages("maosDockGame", [json.dumps(dict(state=state, name=self.name, **more))])

    def playing(self):
        return self.state == "playing"

    def send(self, line):
        p = self.proc
        if p and p.poll() is None:
            try:
                p.stdin.write(line + "\n")
                p.stdin.flush()
            except OSError:
                pass

    def pad_mode(self, mode):
        try:
            self.console.send({"t": "pad", "mode": mode})
        except OSError:
            pass

    def core_file(self):
        """The pinned core for this PC, from the console the first time."""
        got = self.console.read("core", self.core, self.rom, self.profile)
        if got is None:
            raise OSError("no core " + self.core + " for the Dock")
        data, sha = got
        if not sha or hashlib.sha256(data).hexdigest() != sha:
            raise OSError("the core " + self.core + " is not the pinned one")
        target = CORES / f"{self.core}-{sha[:16]}_libretro.so"
        if not target.is_file():
            CORES.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                so = [n for n in z.namelist() if n.endswith(".so") and "/" not in n]
                if not so:
                    raise OSError("no core in the zip")
                tmp = target.with_suffix(".new")
                tmp.write_bytes(z.read(so[0]))
                os.replace(tmp, target)
        return target

    def run(self):
        tmp = self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="maos-game-", dir=runtime()))
        try:
            self.tell("loading", progress=0)
            core = self.core_file()
            got = self.console.read("rom", self.core, self.rom, self.profile,
                                    progress=lambda done, size: self.tell("loading", progress=round(100 * done / max(1, size))))
            if got is None:
                return self.tell("ended", error="Ce jeu n'est pas sur la console")
            (tmp / self.rom).write_bytes(got[0])
            if not self.console.local:
                saves.settle(self.console)
            for kind in ("srm", "state"):
                save = self.console.read(kind, self.core, self.rom, self.profile)
                if save is not None:
                    self.marks[kind] = saves.mark(save[0])
                    (tmp / f"{self.base}.{kind}").write_bytes(save[0])
            self.has_state = (tmp / f"{self.base}.state").is_file()
            (tmp / "system").mkdir()
            args = [sys.executable, str(HERE / "maos-play.py"), "--core", str(core), "--game", str(tmp / self.rom),
                    "--save", str(tmp / f"{self.base}.srm"), "--state", str(tmp / f"{self.base}.state"),
                    "--system", str(tmp / "system")] + os.environ.get("MAOS_PLAY_ARGS", "").split()
            self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            if self.stopping:
                self.send("quit")
            for line in self.proc.stdout:
                self.heard(line.split(), tmp)
            self.proc.wait()
            self.give_back("srm", tmp)                   # the last of it
            if self.frozen:
                self.tell("ended", error="Le jeu ne répondait plus")
            else:
                self.tell("ended")
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            print(f"game: {e}", flush=True)
            self.tell("ended", error="Ce jeu ne peut pas démarrer sur la télé")
        finally:
            self.done = True
            self.pad_mode("")
            shutil.rmtree(tmp, ignore_errors=True)

    def heard(self, w, tmp):
        if not w:
            return
        if w[0] == "ready":
            self.pad_mode("game")                         # every button, to the game
            self.tell("playing")
        elif w[0] == "saved":
            self.give_back("srm", tmp)
        elif w[0] == "state-saved":
            self.has_state = self.give_back("state", tmp) or self.has_state
            self.tell("paused", state_saved=True, has_state=self.has_state, frame=self.frame_url())
        elif w[0] in ("frame", "no-frame") and self.state == "pausing":
            f = tmp / "frame.bmp"
            self.frame = f.read_bytes() if w[0] == "frame" and f.is_file() else None
            self.frames += 1
            self.send("hide")
            self.tell("paused", has_state=self.has_state, frame=self.frame_url())
        elif w[0] == "state-loaded":
            self.resume()
        elif w[0] == "pause":                             # a controller of the Dock's own
            self.pause()

    def give_back(self, kind, tmp):
        f = tmp / f"{self.base}.{kind}"
        if not f.is_file():
            return False
        data = f.read_bytes()
        if not data or saves.mark(data) == self.marks.get(kind, ""):
            return bool(data)                             # the console has it already
        given = saves.give(self.console, kind, self.core, self.rom, self.profile, data, self.marks.get(kind, ""))
        if given:
            self.marks[kind] = saves.mark(data)
        return given

    def pad(self, player, button, pressed):
        if isinstance(player, int) and isinstance(button, str) and BUTTON.match(button):
            self.send(f"pad {player} {button} {1 if pressed else 0}")

    def axes(self, player, *v):
        """The sticks: these consoles have none (the left one comes as the cross)."""

    def frame_url(self):
        return f"/dock/game-frame?{self.frames}" if self.frame else ""

    def pause(self):
        """As on the console: the game frozen behind the menu (its picture, now)."""
        if self.state != "playing":
            return
        self.state = "pausing"
        self.send("pause")
        self.pad_mode("")                                 # the menu's words, to the page
        self.send(f"frame {self.tmp / 'frame.bmp'}")      # then hidden, the page in front
        threading.Timer(FROZEN_S, self.unstick, [self.frames]).start()

    def unstick(self, frames):
        """No answer to the pause: the game is frozen, Home gets out of it all the same."""
        if self.state == "pausing" and self.frames == frames and self.proc and self.proc.poll() is None:
            print("game: frozen, stopped", flush=True)
            self.frozen = True
            self.proc.kill()

    def resume(self):
        self.frame = None
        self.pad_mode("game")
        self.send("show")
        self.send("resume")
        self.tell("playing")

    def menu(self, action):
        if self.state != "paused":
            return False
        if action == "resume":
            self.resume()
        elif action == "save":
            self.send("save-state")
        elif action == "load" and self.has_state:
            self.send("load-state")
        elif action == "quit":
            self.send("quit")
        else:
            return False
        return True

    def stop(self):
        """The console left: the game ends (its saves have nowhere else to go)."""
        self.stopping = True
        self.send("quit")


# The console's own start screen (ui/css/maos.css, .boot-logo): the logo beside
# the name, the same sizes; its blue dot slowly pulses. One line, no order.
WAITING = """<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>maOS</title>
<style>html,body{margin:0;height:100%;overflow:hidden;cursor:none}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;background:#f4f5f8;
color:#6b7080;font:500 4.1vh Inter,Roboto,system-ui,sans-serif}
.logo{display:flex;align-items:center;gap:.3em;font-size:9vh;letter-spacing:-.03em;line-height:1;color:#1d2028}
.logo svg{width:.92em;height:.92em;overflow:visible}b{font-weight:500;color:#36b9e8}p{margin:6vh 0 0}
.top{animation:pulse 2.4s cubic-bezier(.22,1,.36,1) infinite alternate}@keyframes pulse{to{opacity:.25}}
@media (prefers-reduced-motion:reduce){.top{animation:none}}</style>
<body><div class="logo"><svg viewBox="0 0 40 40" fill="#1d2028" aria-hidden="true"><circle class="top" cx="20" cy="8" r="6" fill="#36b9e8"/>
<circle cx="8" cy="20" r="6"/><circle cx="32" cy="20" r="6"/><circle cx="20" cy="32" r="6"/></svg>
<span>ma<b>OS</b></span></div><p>En attente de la console</p>
<script>setInterval(function(){fetch('/state').then(function(r){return r.json()})
.then(function(s){if(s.ready)location.reload()}).catch(function(){})},2000)</script>"""


def handler(dock, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="text/plain; charset=utf-8", extra=()):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def app_host(self):
            """http://<id>.apps.localhost:<port>/: an app carried in its package, its own
            origin apart from the interface's (as https://<id>.apps.maos.invalid/ on the
            console): it reaches nothing else here, not the bridge, not its key."""
            m = re.fullmatch(r"([a-z0-9-]{1,64})\.apps\.localhost:%d" % port, self.headers.get("Host") or "")
            return m and m.group(1)

        def app_file(self, app):
            console = dock.console
            path = urllib.parse.unquote(self.path.split("?", 1)[0].split("#", 1)[0])
            rel = (path[1:] if path.startswith("/") else path) or "index.html"
            if rel.endswith("/"):
                rel += "index.html"
            parts = rel.split("/")
            if console is None or len(rel) > 1024 or any(not p or p.startswith(".") or "\\" in p or ":" in p for p in parts):
                return self.reply(404, b"")
            key = f"app:{app}/{rel}"
            got = dock.files.get(key)
            if got is None:
                got = console.app_file(app, rel)
                if got is None:
                    return self.reply(404, b"")
                if not console.local and len(got[1]) <= CHUNK * 2 and dock.files_size + len(got[1]) <= APP_CACHE:
                    dock.files[key] = got
                    dock.files_size += len(got[1])
            ctype = got[0]
            if ctype.startswith("text/") or ctype.endswith(("javascript", "json", "xml")):
                ctype += "; charset=utf-8"
            self.reply(200, got[1], ctype)

        def mine(self):
            # Only the kiosk on this machine, by this shell's own name (no other
            # name pointed at 127.0.0.1 reaches the bridge).
            if self.headers.get("Host") not in hosts:
                self.reply(403, b"no")
                return False
            return True

        def do_POST(self):
            if not self.mine():
                return
            if self.path != "/bridge":
                return self.reply(404, b"")
            try:
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(min(n, 1 << 20)))
                if not hmac.compare_digest(str(req.get("key", "")), dock.page_key):
                    return self.reply(403, b"{}", "application/json")
                value = dock.bridge(str(req.get("method", "")), list(req.get("args") or []))
                out = json.dumps({"value": value}).encode()
            except KeyError as e:
                out = json.dumps({"error": f"unknown method {e}"}).encode()
            except (ValueError, TypeError) as e:
                out = json.dumps({"error": str(e)}).encode()
            self.reply(200, out, "application/json")

        def do_GET(self):
            app = self.app_host()
            if app:
                return self.app_file(app)
            if not self.mine():
                return
            path = self.path.split("?", 1)[0]
            if path == "/state":
                console = dock.console
                state = {"console": console is not None and not console.local and dock.ui_dir is not None,
                         "ready": dock.ui_dir is not None, "version": VERSION, "interface": dock.ui_version,
                         "calls": console.timing() if console else None}
                return self.reply(200, json.dumps(state).encode(), "application/json")
            if path == "/dock/bridge.js":
                return self.reply(200, (HERE / "bridge.js").read_bytes(), "text/javascript; charset=utf-8")
            if path == "/dock/bridge.json":
                return self.reply(200, (HERE / "bridge.json").read_bytes(), "application/json")
            if path == "/dock/game-frame":                # the game behind its pause menu
                game = dock.game
                if not game or not game.frame:
                    return self.reply(404, b"", "text/plain")
                return self.reply(200, game.frame, "image/bmp")
            if path == "/events":
                return self.events()
            if path.startswith("/files/"):
                return self.console_file(path[len("/files/"):])
            ui = dock.ui_dir
            if ui is None:
                return self.reply(200, WAITING.encode(), "text/html; charset=utf-8")
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (ui / rel).resolve()
            if ui.resolve() not in f.parents or not f.is_file():
                return self.reply(404, b"")
            body = f.read_bytes()
            if rel == "index.html":
                if dock.updates and dock.console is dock.local:
                    dock.updates.shown()
                # The bridge before the interface's own scripts, with the page's key.
                shim = ('<script>window.maosKey = %s; window.maosRun = %s;</script><script src="/dock/bridge.js"></script>'
                        % (json.dumps(dock.page_key), json.dumps(dock.run))).encode()
                body = body.replace(b"<head>", b"<head>" + shim, 1)
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            self.reply(200, body, ctype)

        def console_file(self, rel):
            console = dock.console
            if console is None or ".." in rel.split("/"):
                return self.reply(404, b"")
            got = dock.files.get(rel)
            if got is None:
                got = console.file(rel)
                if got is None:
                    return self.reply(404, b"")
                if not console.local:            # its own are on its disk, and may change
                    dock.files[rel] = got
            self.reply(200, got[1], got[0])

        def events(self):
            q = queue.Queue()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            dock.pages.append(q)
            if not self.path.endswith("?run=" + dock.run):   # it was open before this start: every call of its would be refused
                q.put({"name": "__reload", "args": []})
            game = dock.game
            if game and not game.done and getattr(game, "last", None):
                q.put({"name": "maosDockGame", "args": [game.last]})    # a page loaded again during a game
            try:
                while True:
                    try:
                        msg = q.get(timeout=15)
                        self.wfile.write(b"data: " + json.dumps(msg).encode() + b"\n\n")
                    except queue.Empty:
                        self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                dock.pages.remove(q)

    return Page


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--key-file", required=True, help="the key shared with the console at pairing (hex)")
    ap.add_argument("--link", default="0.0.0.0:8472", help="where the console comes (host:port)")
    ap.add_argument("--page", type=int, default=8480, help="the kiosk's port, on 127.0.0.1 only")
    a = ap.parse_args()
    key = bytes.fromhex(pathlib.Path(a.key_file).read_text().strip())
    if len(key) < 16:
        sys.exit("the key must be 16 bytes at least")
    dock = Dock(key, alone=not os.path.exists(os.path.expanduser("~/dock/dock-only")))
    host, port = a.link.rsplit(":", 1)
    threading.Thread(target=dock.serve_link, args=(host, int(port)), daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", a.page), handler(dock, a.page))
    srv.daemon_threads = True
    dock.pads.start()
    dock.power.start(a.page)

    def leave():
        dock.power.finish()
        os._exit(0)
    # The service stops: the game ends first, its save written.
    signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=leave, daemon=True).start())
    print(f"page: http://127.0.0.1:{a.page}/", flush=True)
    if dock.local:
        dock.own()
    srv.serve_forever()


if __name__ == "__main__":
    main()
