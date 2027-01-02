#!/usr/bin/env python3
"""maOS on the Kubb: its shell (docs/KUBB.md). Python 3, standard library only,
like the server.

  python3 dock/maos-dock.py [--page 8480]

The kiosk (Chromium) shows the interface (ui/) from http://127.0.0.1:<page>/,
where this shell offers it the same bridge as the Android shell (docs/BRIDGE.md,
read here as dock/bridge.json). What the console has (profiles, games, saves,
server) is local.py; the games on the TV are here and in dolphin.py; the
controllers, pads.py.
"""
import argparse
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
import sys
import tempfile
import threading
import time
import urllib.parse
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bluetooth                          # these, beside this file
import dolphin
import internet
import local
import pads
import pointer
import power
import saves
import soh
import speed
import updates
import steam
import youtube

HERE = pathlib.Path(__file__).resolve().parent
VERSION = "0.7.28"          # this shell, shown next to the interface's version
RESTART = 3                # the exit code after an update: the service starts it again
# The emulators, ready to play, by their SHA-256.
CORES = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "maos-dock" / "cores"
SAFE = re.compile(r"^[A-Za-z0-9_.()\[\] -]+$")   # as Games.safeName (Android)
BUTTON = re.compile(r"^[a-z0-9]{1,8}$")
BRIDGE = json.loads((HERE / "bridge.json").read_text(encoding="utf-8"))

PROGRAMS = {"youtube": youtube.YouTube, "internet": internet.Internet, "steam": steam.Steam}     # what the page may open besides the games

# The portable console's own methods: what this one says, having none of it.
HAND = {
    "setBrightness": None,
    "getSystemBrightness": 1.0,
    "pauseKiosk": None,
    "resumeKiosk": None,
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


class Dock:
    def __init__(self):
        self.page_key = secrets.token_hex(16)    # the maOS page's only (window.maosKey)
        self.run = secrets.token_hex(4)          # this start: a page of the one before has an old key
        self.game = None                         # the game on the TV, if any
        self.power = power.Power(self)
        self.pages = []                          # one queue per open page (its events)
        self.volume = 50
        self.volume_at = -9.0                    # when it was last looked at
        self.app_open = False
        self.app_pad = ""                        # the open app's controller ("game": every button)
        self.pads = pads.Pads(self)
        self.bluetooth = bluetooth.Bluetooth(lambda state: self.to_pages("maosControllerEvent", [json.dumps({"state": state})]))
        self.lock = threading.Lock()
        self.updates = updates.Updates(local.HOME, VERSION, lambda name, value: self.to_pages(name, [json.dumps(value)]),
                                       self.in_use, lambda: os._exit(RESTART), self.reload)
        self.local = local.Local(lambda name, args: self.to_pages(name, args), self.reload, self.updates)
        self.look()

    def look(self):
        """The interface to show, now."""
        self.ui_dir, self.ui_version = self.updates.ui_dir(), self.updates.ui_version()
        self.app_pad = ""

    def reload(self):
        self.look()
        self.to_pages("__reload", [])

    def in_use(self):
        """Something its restart would cut short."""
        return bool(self.game and not self.game.done) or self.app_open or bool(self.local.server.running)

    def start(self):
        speed.game(False)                        # a shell stopped mid-game left it so
        for kind in (dolphin.Dolphin, soh.Soh):
            try:
                dolphin.recover(self.local, kind)    # a game cut short
            except (OSError, ValueError) as e:
                print(f"game: {kind.core}: {e}", flush=True)
        self.local.start()
        self.updates.start()
        threading.Timer(20, self.updates.started).start()

    def in_game(self):
        """A game, or an app that took the controller, has every button."""
        game = self.game
        if game and not game.done:
            return game.playing()
        return self.app_pad == "game"

    def button(self, name, args):
        """A controller's word or button (pads.py). A game has it all; Home opens the pause menu."""
        game = self.game
        if name == "maosPad" and args and getattr(game, "typing", False) and not game.done:
            game.word(args[0])                   # the keyboard over its page (internet.py)
            return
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
        if name != "maosAppAxes":                # the games' only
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
        return self.local.call(method, list(args))

    # Answered here; the rest by local.py (do_...).
    def screen_getPlace(self):
        return "dock"

    def screen_getShellVersion(self):
        return VERSION

    def screen_ready(self):
        self.updates.ready()

    def screen_linkServer(self, address):
        """The family's server, its address typed on the TV; the rest comes as maosServerEvent."""
        if not isinstance(address, str):
            return False
        self.local.server.link(address)
        return True

    def screen_restartUi(self):
        self.reload()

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
        """By PipeWire (the Kubb), else by ALSA's mixer (without it)."""
        self.volume = max(0, min(100, int(percent)))
        self.volume_at = time.monotonic()
        if run_quiet(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{self.volume / 100:.2f}"]) is None:
            run_quiet(["amixer", "-q", "sset", "PCM", f"{self.volume}%"])
        self.to_pages("maosVolumeEvent", [self.volume])
        return True

    def screen_setAppOpen(self, is_open):
        self.app_open = bool(is_open)

    def screen_listControllers(self):
        """Everyone connected, in the order of the players."""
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

    def screen_playGame(self, core, rom, profile, name):
        if not all(isinstance(x, str) and SAFE.match(x) and ".." not in x for x in (core, rom, profile)):
            return "no-rom"
        with self.lock:
            if self.game and not self.game.done:
                return "ok"                      # one game at a time: that one goes on
            name = name or rom.rsplit(".", 1)[0]
            if core == "dolphin":                # a GameCube or Wii disc
                self.game = dolphin.Dolphin(self, self.local, rom, profile, name)
            elif soh.plays(self.local, rom):     # Ocarina of Time, at 60 pictures a second
                self.game = soh.Soh(self, self.local, rom, profile, name)
            else:
                self.game = Game(self, self.local, core, rom, profile, name)
        threading.Thread(target=self.play, args=(self.game,), daemon=True).start()
        return "ok"

    def screen_listSteam(self):
        return json.dumps(steam.games())

    def screen_openProgram(self, name):
        game = next((g for g in steam.games() if name == "steam-" + g["id"]), None) if name not in PROGRAMS else None
        if name not in PROGRAMS and not game:
            return "none"
        with self.lock:
            if not self.game or self.game.done:
                self.game = steam.Game(self, game["id"], game["name"]) if game else PROGRAMS[name](self)
                threading.Thread(target=self.program, args=(self.game,), daemon=True).start()
        return "ok"

    def program(self, program):
        pointer.here()
        program.run()
        pointer.aside()

    def mouse_aside(self):
        if not self.game or self.game.done:
            threading.Timer(1, pointer.aside).start()

    def play(self, game):
        """The game, from its save made the newest to its last one sent."""
        choice = self.local.before_game(game.profile, game.rom)
        if choice:                               # two consoles moved on: the page asks which one
            game.done = True
            return self.to_pages("maosSaveChoice", [json.dumps(choice)])
        speed.game(True)
        try:
            game.run()
        finally:
            speed.game(False)
            self.local.after_game()
            pointer.aside()

    def screen_powerOptions(self):
        return json.dumps(self.power.options())

    def screen_power(self, what):
        return self.power.ask(what)

    def screen_gameMenu(self, action):
        game = self.game
        return bool(game and game.menu(action))


FROZEN_S = 6


STICKS = {"mupen64plus_next"}      # the cores that know sticks; the others have the left one as the cross
CROSS = ("up", "down", "left", "right")


class Game:
    """One game on the TV, played by maos-play.py on a copy in memory, gone at
    the end. Every save the player writes goes to the console's (local.py) at once."""

    def __init__(self, dock, local, core, rom, profile, name):
        self.dock, self.local = dock, local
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
        self.stick = {}                   # per player: the left stick away from its middle
        self.marks = {}                   # the saves as they are kept, by their marks
        self.frame = None                 # the picture behind the pause menu (BMP)
        self.frames = 0
        self.unseen = None                                # a save kept (True) or not (False), to say with the pause menu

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

    def core_file(self):
        """The pinned core for this PC, unpacked the first time."""
        got = self.local.read("core", self.core, self.rom, self.profile)
        if got is None:
            raise OSError("no core " + self.core + " for this PC")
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
            got = self.local.read("rom", self.core, self.rom, self.profile)
            if got is None:
                return self.tell("ended", error="Ce jeu n'est pas sur la console")
            (tmp / self.rom).write_bytes(got[0])
            for kind in ("srm", "state"):
                save = self.local.read(kind, self.core, self.rom, self.profile)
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
            kept = self.give_back("srm", tmp)            # the last of it
            if kept is False:
                self.tell("ended", error="Sauvegarde impossible")
            elif self.frozen:
                self.tell("ended", error="Le jeu ne répondait plus")
            else:
                self.tell("ended")
        except (OSError, ValueError, zipfile.BadZipFile) as e:
            print(f"game: {e}", flush=True)
            self.tell("ended", error="Ce jeu ne peut pas démarrer sur la télé")
        finally:
            self.done = True
            shutil.rmtree(tmp, ignore_errors=True)

    def heard(self, w, tmp):
        if not w:
            return
        if w[0] == "ready":
            self.tell("playing")
        elif w[0] == "saved":                             # "saved new": the player just saved in the game
            kept = self.give_back("srm", tmp)
            if kept is False or w[1:] == ["new"]:
                self.confirm(bool(kept))
        elif w[0] in ("state-saved", "state-failed"):
            kept = w[0] == "state-saved" and bool(self.give_back("state", tmp))
            self.has_state = kept or self.has_state
            self.tell("paused", state_saved=kept, save_failed=not kept, has_state=self.has_state, frame=self.frame_url())
        elif w[0] in ("frame", "no-frame") and self.state == "pausing":
            f = tmp / "frame.bmp"
            self.frame = f.read_bytes() if w[0] == "frame" and f.is_file() else None
            self.frames += 1
            self.send("hide")
            kept, self.unseen = self.unseen, None
            self.tell("paused", state_saved=kept is True, save_failed=kept is False, has_state=self.has_state, frame=self.frame_url())
        elif w[0] == "state-loaded":
            self.resume()
        elif w[0] == "pause":
            self.pause()

    def confirm(self, kept):
        """Said on the screen, once the console has it (or could not): over the game, or with the pause menu coming."""
        if self.state == "playing":
            self.send("notice " + ("saved" if kept else "failed"))
        else:
            self.unseen = kept

    def give_back(self, kind, tmp):
        """True: the console has it; False: it could not be written in its place; None: there is none."""
        f = tmp / f"{self.base}.{kind}"
        data = f.read_bytes() if f.is_file() else b""
        if not data:
            return None
        if saves.mark(data) == self.marks.get(kind, ""):
            return True                                   # kept already
        given = saves.give(self.local, kind, self.core, self.rom, self.profile, data)
        if given:
            self.marks[kind] = saves.mark(data)
        return given

    def pad(self, player, button, pressed):
        if isinstance(player, int) and isinstance(button, str) and BUTTON.match(button):
            # The left stick is said as the cross too: only a real cross goes to a game that knows sticks.
            if pressed and button in CROSS and self.stick.get(player):
                return
            self.send(f"pad {player} {button} {1 if pressed else 0}")

    def axes(self, player, lx, ly, rx, ry, *_):
        if self.core in STICKS and isinstance(player, int):
            self.stick[player] = max(abs(lx), abs(ly)) > 30
            self.send(f"axes {player} {int(lx)} {int(ly)} {int(rx)} {int(ry)}")

    def frame_url(self):
        return f"/dock/game-frame?{self.frames}" if self.frame else ""

    def pause(self):
        """The game frozen behind the menu (its picture, now)."""
        if self.state != "playing":
            return
        self.state = "pausing"
        self.send("pause")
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
        """The Kubb goes off: the game ends."""
        self.stopping = True
        self.send("quit")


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
            path = urllib.parse.unquote(self.path.split("?", 1)[0].split("#", 1)[0])
            rel = (path[1:] if path.startswith("/") else path) or "index.html"
            if rel.endswith("/"):
                rel += "index.html"
            parts = rel.split("/")
            if len(rel) > 1024 or any(not p or p.startswith(".") or "\\" in p or ":" in p for p in parts):
                return self.reply(404, b"")
            got = dock.local.app_file(app, rel)
            if got is None:
                return self.reply(404, b"")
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
                state = {"ready": dock.ui_dir is not None, "version": VERSION, "interface": dock.ui_version}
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
            if path.startswith("/dock/steam/"):           # a game of Steam's: its picture
                got = steam.cover(path[len("/dock/steam/"):])
                return self.reply(200 if got else 404, got or b"", "image/jpeg")
            if path == "/events":
                return self.events()
            if path.startswith("/files/"):
                return self.console_file(path[len("/files/"):])
            ui = dock.ui_dir
            if ui is None:
                return self.reply(503, b"no interface")
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (ui / rel).resolve()
            if ui.resolve() not in f.parents or not f.is_file():
                return self.reply(404, b"")
            body = f.read_bytes()
            if rel == "index.html":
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
            got = None if ".." in rel.split("/") else dock.local.file(rel)
            if got is None:
                return self.reply(404, b"")
            self.reply(200, got[1], got[0])

        def events(self):
            q = queue.Queue()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            dock.pages.append(q)
            dock.mouse_aside()                   # once it is drawn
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
    ap.add_argument("--key-file", help=argparse.SUPPRESS)    # said by the services installed before 0.7.0
    ap.add_argument("--page", type=int, default=8480, help="the kiosk's port, on 127.0.0.1 only")
    a = ap.parse_args()
    dock = Dock()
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
    dock.start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
