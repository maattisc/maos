#!/usr/bin/env python3
"""dock-players-test.py: several players, the same in everything the Kubb runs.

Each engine (a GameCube game, a retro game, an app) goes through the same
scenes, up to what the game itself receives: someone who comes late, a
controller cut and back, one replaced, a fifth one. A new engine is one more class here. No controller nor game needed.
"""
import hashlib
import importlib.util
import io
import json
import os
import pathlib
import queue
import shutil
import socket
import struct
import sys
import tarfile
import tempfile
import threading
import time
import types
import unittest
import zipfile

HOME = tempfile.mkdtemp(prefix="maos-players-")
os.environ["HOME"] = HOME
os.environ.pop("XDG_CACHE_HOME", None)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dock"))
import dolphin  # noqa: E402
import pads  # noqa: E402
import speed  # noqa: E402
import internet  # noqa: E402
import pointer  # noqa: E402
import steam  # noqa: E402
import youtube  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "dock" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shell, play = load("maos_dock", "maos-dock.py"), load("maos_play", "maos-play.py")
SOUTH = 0x130


class Rule(unittest.TestCase):
    def test_the_same_as_the_portable_consoles(self):
        seats, checked = [], 0
        for line in (ROOT / "tools/ci/seats.tsv").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                seats = []
            elif not line.startswith("#"):
                held, here, want, *own = ([] if w == "-" else w.split(",") for w in line.split("\t"))
                if own:
                    continue                           # the portable's own controller (Seats.java)
                seats = pads.seated(seats, here, held == ["1"])
                self.assertEqual(seats, want, line)
                checked += 1
        self.assertGreater(checked, 10)


class Scenes:
    """What every engine must do; down() is who holds the bottom button, as the game gets it."""

    def setUp(self):
        self.dock = shell.Dock()
        self.pads = self.dock.pads
        self.pads.wanted = []

    def link(self, address):
        """A controller comes."""
        p = pads.Pad(os.open(os.devnull, os.O_RDONLY), "Wireless Controller", pads.SONY, address, {})
        self.pads.pads["/dev/input/" + address] = p
        self.pads.settle()
        return p

    def push(self, p, on=True):
        self.pads.said(p, p.take(pads.EVENT.pack(0, 0, pads.EV_KEY, SOUTH, int(on))))

    def test_someone_comes_late(self):
        first = self.link("AA:01")
        self.start()
        self.push(first)
        self.assertEqual(self.down(), {0})
        self.push(self.link("AA:02"))
        self.assertEqual(self.down(), {0, 1})
        self.push(first, False)
        self.assertEqual(self.down(), {1})

    def test_cut_and_back(self):
        one, two = self.link("AA:01"), self.link("AA:02")
        self.start()
        self.push(one)
        self.push(two)
        self.assertEqual(self.down(), {0, 1})
        self.pads.gone("/dev/input/AA:01")
        self.assertEqual(self.down(), {1})                             # nothing stays pushed
        self.push(self.link("AA:01"))
        self.assertEqual(self.down(), {0, 1})                          # its own seat

    def test_another_one_takes_over(self):
        self.link("AA:01")
        self.start()
        self.pads.gone("/dev/input/AA:01")
        self.push(self.link("AA:02"))
        self.assertEqual(self.down(), {0})

    def test_a_fifth_one_is_nobodys(self):
        own = [self.link(f"AA:0{n}") for n in range(1, 6)]
        self.start()
        for p in own:
            self.push(p)
        self.assertEqual(self.down(), {0, 1, 2, 3})
        self.assertEqual([p["player"] for p in self.pads.players()], [1, 2, 3, 4, 0])


class Sticks(unittest.TestCase):
    """The sticks go to the cores that know them, without the cross the left one also makes."""

    def said(self, core):
        g = shell.Game(None, None, core, "game.z64", "p-lola", "Game")
        out = []
        g.send = out.append
        g.axes(0, 0, -80, 5, 0, 0, 0)
        g.pad(0, "up", True)
        g.pad(0, "south", True)
        g.pad(0, "up", False)
        g.axes(0, 0, 0, 0, 0, 0, 0)
        g.pad(0, "up", True)
        return out

    def test_a_core_with_sticks(self):
        self.assertEqual(self.said("mupen64plus_next"),
                         ["axes 0 0 -80 5 0", "pad 0 south 1", "pad 0 up 0", "axes 0 0 0 0 0", "pad 0 up 1"])

    def test_a_core_without(self):
        self.assertEqual(self.said("fceumm"), ["pad 0 up 1", "pad 0 south 1", "pad 0 up 0", "pad 0 up 1"])


class GameCube(Scenes, unittest.TestCase):
    def start(self):
        g = self.dock.game = dolphin.Dolphin(self.dock, None, "game.rvz", "p-lola", "Game")
        self.assertEqual(g.setup(), [6] * 4)                           # a controller in every port
        self.ends = [os.open(g.user / f"Pipes/maos{n}", os.O_RDONLY | os.O_NONBLOCK) for n in range(1, 5)]
        self.held, g.state = set(), "playing"
        self.addCleanup(lambda: [os.close(e) for e in [*self.ends, *g.fds.values()]])

    def down(self):
        name = dolphin.BUTTONS["south"]
        for n, e in enumerate(self.ends):
            try:
                lines = os.read(e, 65536).decode().splitlines()
            except BlockingIOError:
                continue
            for line in lines:
                if line == "PRESS " + name:
                    self.held.add(n)
                elif line == "RELEASE " + name:
                    self.held.discard(n)
        return set(self.held)


class Speed(unittest.TestCase):
    """The chips awake for a game, as before after it; a machine without these settings: nothing."""

    def test_a_game(self):
        was, speed.SYS = speed.SYS, pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(setattr, speed, "SYS", was)
        speed.game(True)
        card, cpu = speed.SYS / "class/drm/card0", speed.SYS / "devices/system/cpu/cpu3/cpufreq"
        for d in (card, cpu):
            d.mkdir(parents=True)
        (card / "gt_RPn_freq_mhz").write_text("300\n")
        (cpu / "cpuinfo_max_freq").write_text("4500000\n")
        now = lambda: tuple(f.read_text() for f in (card / "gt_min_freq_mhz", cpu / "energy_performance_preference", cpu / "scaling_max_freq"))  # noqa: E731
        (cpu / "energy_performance_preference").write_text("")
        speed.game(True)
        self.assertEqual(now(), ("700", "performance", str(speed.PROCESSOR_MHZ * 1000)))
        speed.game(False)
        self.assertEqual(now(), ("300", "balance_performance", "4500000"))


class YouTube(unittest.TestCase):
    """dock/youtube.py, with a made-up program in its place."""

    def setUp(self):
        for d in (youtube.CACHE, youtube.USER):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True)
        self.dock, self.said, self.lent = shell.Dock(), [], []
        self.dock.to_pages = lambda name, args: self.said.append(json.loads(args[0])) if name == "maosDockGame" else None
        self.dock.pads.lend = self.lent.append

    def put(self, does):
        f = youtube.CACHE / f"youtube-{youtube.VERSION}/vacuumtube"
        f.parent.mkdir()
        f.write_text(f'#!/bin/sh\necho "$@" > "$HOME/asked"\n{does}\n')
        f.chmod(0o755)

    def until(self, what):
        end = time.monotonic() + 10
        while not what() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(what())

    def test_home_closes_it(self):
        self.put("exec sleep 30")
        (youtube.USER / "config.json").write_text('{"volume": 40, "auto_update": true}')
        self.assertEqual(self.dock.screen_openProgram("other"), "none")
        self.assertEqual(self.dock.screen_openProgram("youtube"), "ok")
        it = self.dock.game
        self.until(it.playing)
        self.dock.screen_openProgram("youtube")
        self.assertIs(self.dock.game, it)                # one at a time
        self.assertTrue(self.dock.in_use())              # no update meanwhile
        self.until((pathlib.Path(HOME) / "asked").is_file)
        self.dock.button("maosPad", ["home"])
        self.until(lambda: it.done)
        self.assertEqual([s["state"] for s in self.said], ["loading", "playing", "ended"])
        self.assertTrue(all(s["program"] and "error" not in s for s in self.said))
        self.assertEqual(self.lent, [True, False])
        kept = json.loads((youtube.USER / "config.json").read_text())
        self.assertEqual((kept["volume"], kept["auto_update"], kept["adblock"]), (40, False, True))

    def test_left_from_its_own_menu_or_broken(self):
        self.put("exit 0")
        self.dock.screen_openProgram("youtube")
        self.until(lambda: self.dock.game.done)
        self.assertNotIn("error", self.said[-1])
        shutil.rmtree(youtube.CACHE)
        youtube.CACHE.mkdir()
        self.put("exit 3")
        self.dock.screen_openProgram("youtube")
        self.until(lambda: self.dock.game.done and self.said[-1]["state"] == "ended")
        self.assertIn("error", self.said[-1])

    def test_only_the_pinned_one(self):
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as t:
            f = tarfile.TarInfo("VacuumTube-x64/vacuumtube")
            f.size, f.mode = 4, 0o755
            t.addfile(f, io.BytesIO(b"prog"))
        old = youtube.CACHE / "youtube-1.0"
        old.mkdir()
        was = youtube.server.ask, youtube.SHA256
        self.addCleanup(lambda: (setattr(youtube.server, "ask", was[0]), setattr(youtube, "SHA256", was[1])))
        youtube.server.ask = lambda url: io.BytesIO(out.getvalue())
        with self.assertRaises(OSError):
            youtube.program()
        self.assertTrue(old.is_dir())
        youtube.SHA256 = hashlib.sha256(out.getvalue()).hexdigest()
        place = youtube.program()
        self.assertEqual((place / "vacuumtube").read_bytes(), b"prog")
        self.assertTrue(os.access(place / "vacuumtube", os.X_OK))
        self.assertEqual([p.name for p in youtube.CACHE.iterdir()], [place.name])


class Steam(unittest.TestCase):
    """dock/steam.py, with a made-up Steam in its place."""
    until = YouTube.until

    def setUp(self):
        self.dock, self.said, self.lent = shell.Dock(), [], []
        self.dock.to_pages = lambda name, args: self.said.append(json.loads(args[0])) if name == "maosDockGame" else None
        self.dock.pads.lend = self.lent.append
        self.here = pathlib.Path(tempfile.mkdtemp())
        self.real = steam.in_game
        for name, other in (("STEAM", self.here / "steam"), ("CLOSE_S", 3), ("in_game", lambda: self.gaming)):
            self.addCleanup(setattr, steam, name, getattr(steam, name))
            setattr(steam, name, other)
        self.gaming = False
        shutil.rmtree(steam.USER, ignore_errors=True)

    def put(self, open_, shutdown="touch \"$HOME/asked\""):
        f = self.here / "steam"
        f.write_text(f'#!/bin/sh\n[ "$1" = -shutdown ] && {{ {shutdown}; exit 0; }}\nzenity --question || exit 9\n{open_}\n')
        f.chmod(0o755)

    def test_home_closes_it_but_not_in_a_game(self):
        language = steam.USER / ".steam/registry.vdf"
        language.parent.mkdir(parents=True)
        language.write_text('"language"\t\t"english"\n"Other"\t"english"\n')
        self.put('while [ ! -f "$HOME/asked" ]; do sleep .05; done')
        self.assertEqual(self.dock.screen_openProgram("steam"), "ok")
        it = self.dock.game
        self.until(it.playing)
        self.assertEqual(language.read_text(), '"language"\t\t"french"\n"Other"\t"english"\n')
        self.gaming = True
        self.dock.button("maosPad", ["home"])
        self.assertFalse(it.stopping)
        self.gaming = False
        self.dock.button("maosPad", ["home"])
        self.until(lambda: it.done)
        self.assertEqual([s["state"] for s in self.said], ["loading", "playing", "ended"])
        self.assertTrue(all(s["program"] and "error" not in s for s in self.said))
        self.assertEqual(self.lent, [True, False])

    def test_deaf_or_not_there(self):
        self.put("sleep 30 & wait", shutdown="true")     # does not close when asked: ended, with what it started
        self.dock.screen_openProgram("steam")
        it = self.dock.game
        self.until(it.playing)
        it.stop()
        self.until(lambda: it.done)
        self.assertNotIn("error", self.said[-1])
        (self.here / "steam").unlink()
        self.dock.screen_openProgram("steam")
        self.until(lambda: self.dock.game is not it and self.dock.game.done)
        self.assertEqual(self.said[-1]["error"], "Steam ne peut pas démarrer")

    def installed(self, app, name, flags=4):
        d = steam.FILES / "steamapps"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"appmanifest_{app}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{app}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n\t"SizeOnDisk"\t\t"12"\n\t"More"\n\t{{\n\t\t"name"\t\t"no"\n\t}}\n}}\n')

    def test_its_games_in_the_library(self):
        for app, name, flags in ((20, "Alba: A Wildlife Adventure", 4), (30, "Proton Experimental", 4), (40, "On its way", 1026),
                                 (50, "Steam Linux Runtime 4.0", 4), (60, "An update waits", 6)):
            self.installed(app, name, flags)
        self.assertEqual(json.loads(self.dock.bridge("listSteam", [])),
                         [{"id": "20", "name": "Alba: A Wildlife Adventure", "size": 12}, {"id": "60", "name": "An update waits", "size": 12}])
        self.assertEqual(self.dock.screen_openProgram("steam-30"), "none")
        art = steam.FILES / "appcache/librarycache/20/0a1b"
        art.mkdir(parents=True)
        (art / "library_600x900.jpg").write_bytes(b"upright")
        self.assertEqual([steam.cover(a) for a in ("20", "60", "../20")], [b"upright", None, None])

    def game(self, windows=(1,)):
        """Alba opened; what its window is asked."""
        did = []

        class Windows:
            def __init__(self, *_): pass
            def shown(self): return list(windows)
            def picture(self): return b"BM"
            def hide(self): did.append("hide")
            def show(self): did.append("show")
            def close(self): pass
        for where, name, other in ((steam.xwindow, "Windows", Windows), (steam, "family", lambda: [7] if self.gaming else []),
                                   (steam, "send", self.sent(did))):
            self.addCleanup(setattr, where, name, getattr(where, name))
            setattr(where, name, other)
        self.installed(20, "Alba")
        self.put('echo "$@ $VKD3D_FRAME_RATE $DXVK_CONFIG" > "$HOME/args"; while [ ! -f "$HOME/asked" ]; do sleep .05; done')
        self.assertEqual(self.dock.screen_openProgram("steam-20"), "ok")
        return self.dock.game, did

    def sent(self, did):
        def send(pids, how):
            did.extend([how.name] * len(list(pids)))
            self.gaming = self.gaming and how.name != "SIGTERM"
        return send

    def test_a_game_paused_and_left(self):
        self.gaming = True
        it, did = self.game()
        self.until(it.playing)
        self.until((steam.USER / "args").is_file)
        self.assertEqual((steam.USER / "args").read_text(), "-silent -nojoy -applaunch 20 60 dxgi.maxFrameRate=60;d3d9.maxFrameRate=60\n")     # Steam out of sight, deaf to Home
        self.dock.button("maosPad", ["home"])
        self.assertEqual((it.state, it.frame, did), ("paused", b"BM", ["SIGSTOP", "hide"]))
        self.assertFalse(it.menu("save"))
        self.assertTrue(it.menu("resume"))
        self.assertEqual((it.state, it.frame, did[2:]), ("playing", None, ["show", "SIGCONT"]))
        self.dock.button("maosPad", ["home"])
        self.assertTrue(it.menu("quit"))
        self.until(lambda: it.done)
        self.assertEqual([s["state"] for s in self.said], ["loading", "playing", "paused", "playing", "paused", "closing", "ended"])
        self.assertTrue(all(s["name"] == "Alba" and not s["program"] and "error" not in s for s in self.said))
        self.assertEqual(self.lent, [True, False])

    def test_a_game_left_by_its_own_menu(self):
        self.gaming = True
        it, _ = self.game()
        self.until(lambda: it.playing() and it.seen)
        self.gaming = False
        self.until(lambda: it.done)
        self.assertTrue((steam.USER / "asked").exists())                       # Steam goes with it
        self.assertNotIn("error", self.said[-1])

    def test_a_game_that_does_not_come(self):
        self.addCleanup(setattr, steam, "START_S", steam.START_S)
        self.addCleanup(setattr, steam, "GAP_S", steam.GAP_S)
        steam.START_S, steam.GAP_S = .5, 3
        self.gaming = True                       # a step of Steam's before the game, then nothing for a while
        it, _ = self.game(windows=())
        self.until(lambda: it.seen)
        self.gaming = False
        time.sleep(1)
        self.assertEqual((it.state, it.stopping), ("loading", False))
        self.until(lambda: it.done)
        self.assertEqual(self.said[-1]["error"], "Alba ne peut pas démarrer")

    def test_sees_a_game_and_its_family(self):
        for pid, up, line in (("21", 1, b"steam\0"), ("22", 21, b"reaper\0SteamLaunch\0AppId=620\0--\0"), ("23", 22, b"a\0"), ("24", 23, b"b\0")):
            (self.here / pid).mkdir()
            (self.here / pid / "cmdline").write_bytes(line)
            (self.here / pid / "stat").write_text(f"{pid} (a (b) c) S {up} 1 1")
        self.assertEqual(steam.family(self.here), [22, 23, 24])

    def test_sees_a_game(self):
        for pid, line in (("12", b"steam\0-gamepadui\0"), ("13", b"reaper\0SteamLaunch\0AppId=620\0--\0")):
            (self.here / pid).mkdir()
            (self.here / pid / "cmdline").write_bytes(line)
            self.assertEqual(self.real(self.here), pid == "13")


class Internet(unittest.TestCase):
    """dock/internet.py, with a made-up Firefox: it finds our extension's way here as the real one does."""
    FIREFOX = """#!%s
import json, os, pathlib, struct, subprocess, sys
home = pathlib.Path(os.environ["HOME"])
at = json.loads((home / ".mozilla/native-messaging-hosts/maos.json").read_text())
p = subprocess.Popen([at["path"], "maos.json", "internet@maos.invalid"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def say(m):
    d = json.dumps(m).encode(); p.stdin.write(struct.pack("=I", len(d)) + d); p.stdin.flush()
while head := p.stdout.read(4):
    m = json.loads(p.stdout.read(struct.unpack("=I", head)[0]))
    with open(home / "asked", "a") as f: print(json.dumps(m), file=f)
    if "edit" in m or "address" in m: say({"typing": True})
    if m.get("word") == "menu": say({"typing": False}); say({"enter": True})
    if m.get("word") == "back": say({"typing": False})
    if "close" in m: sys.exit(0)
""" % sys.executable

    def setUp(self):
        shutil.rmtree(internet.USER, ignore_errors=True)
        (internet.USER / "profile/extensions").mkdir(parents=True)
        (internet.USER / "profile/extensions" / f"{internet.BLOCKER}.xpi").write_bytes(b"there already")
        fox = pathlib.Path(HOME) / "firefox"
        fox.write_text(self.FIREFOX)
        fox.chmod(0o755)
        self.did = did = []

        class Mouse:
            def __getattr__(self, what):
                return lambda *a: did.append((what, *a))

        for where, name, other in ((internet, "FIREFOX", fox), (internet.pointer, "Pointer", Mouse), (internet.pointer, "_kept", None)):
            self.addCleanup(setattr, where, name, getattr(where, name))
            setattr(where, name, other)
        self.dock, self.said = shell.Dock(), []
        self.to_page = []

        def to_pages(name, args):
            self.to_page.append(name)
            if name == "maosDockGame":
                self.said.append(json.loads(args[0]))
        self.dock.to_pages = to_pages

    until = YouTube.until

    def asked(self):
        f = internet.USER / "asked"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.is_file() else []

    def press(self, button):
        for on in (True, False):
            self.dock.button("maosAppPad", [0, button, on])

    def test_all_of_it(self):
        self.assertEqual(self.dock.screen_openProgram("internet"), "ok")
        it = self.dock.game
        self.until(it.playing)
        self.dock.button("maosAppAxes", [0, 100, 0, 0, 50, 0, 0])
        self.until(lambda: {"move", "scroll"} <= {d[0] for d in self.did})
        self.press("left")                                                   # the stick said as the cross
        self.assertNotIn(("key", "left", True), self.did)
        self.dock.button("maosAppAxes", [0, 0, 0, 0, 0, 0, 0])
        self.press("south")
        self.press("down")
        self.assertEqual([d for d in self.did if d[0] in ("button", "key")],
                         [("button", True), ("button", False), ("key", "down", True), ("key", "down", False)])
        # A text: the keyboard is over the page, and the controller is its own, as in the menus.
        for button, way, closes, after in (("west", "left", "menu", [("press", "enter")]), ("north", "erase", "back", [])):
            self.dock.button("maosAppPad", [0, "down", True])
            self.press(button)
            self.until(lambda: it.typing)
            self.until(lambda: [d for d in self.did if d[0] == "key"][-1] == ("key", "down", False))       # nothing stays pressed in the page
            self.assertFalse(self.dock.in_game())
            self.dock.button("maosPad", [way])
            self.did.clear()
            self.dock.button("maosPad", [closes])
            self.until(lambda: self.dock.in_game())
            self.dock.button("maosPad", ["ok"])                              # a menu's word: nothing in the page
            self.until(lambda wanted=after: self.did == wanted)
        self.assertEqual(self.asked(), [{"edit": True}, {"word": "left"}, {"word": "menu"},
                                        {"address": True}, {"word": "erase"}, {"word": "back"}])
        self.assertNotIn("maosPad", self.to_page)
        self.press("west")
        self.until(lambda: it.typing)
        self.dock.button("maosPad", ["home"])
        self.until(lambda: it.done)
        self.assertEqual(self.asked()[-1], {"close": True})
        self.assertEqual(self.said[-1], {"state": "ended", "name": "Navigateur", "program": True})
        prefs = (internet.USER / "profile/user.js").read_text()
        self.assertIn('user_pref("browser.startup.page", 3);', prefs)
        with zipfile.ZipFile(internet.USER / "profile/extensions" / f"{internet.OURS}.xpi") as z:
            self.assertEqual(sorted(z.namelist()), ["internet-google.js", "internet-keys.js", "internet-main.js", "internet-page.js", "internet-words.js", "internet.css", "internet.html",
                                                    "keyboard.js", "manifest.json"])
            css = z.read("internet.css").decode()
        self.assertNotIn(":root {", css)
        self.assertEqual([w for w in ("--accent:", "--fs-m:", "--px: calc", ".key.at") if w not in css], [])

    def test_only_the_pinned_blocker(self):
        f = internet.USER / "profile/extensions" / f"{internet.BLOCKER}.xpi"
        f.unlink()
        self.addCleanup(setattr, internet.server, "ask", internet.server.ask)
        internet.server.ask = lambda url: io.BytesIO(b"another one")
        self.dock.screen_openProgram("internet")
        self.until(lambda: self.dock.game.done)
        self.assertEqual(self.said[-1]["error"], "Le navigateur ne peut pas démarrer")
        self.assertFalse(f.exists())
        self.assertEqual(sorted(p.suffix for p in internet.USER.iterdir() if p.is_file()), [".sh"])


class Pointer(unittest.TestCase):
    """dock/pointer.py's words, heard by a made-up display."""

    def test_it(self):
        here = pathlib.Path(HOME) / "display"
        listen = socket.socket(socket.AF_UNIX)
        listen.bind(str(here))
        listen.listen(1)
        self.addCleanup(listen.close)
        offered = [b"wl_shm", b"wl_seat", b"zwp_virtual_keyboard_manager_v1", b"zwlr_virtual_pointer_manager_v1"]
        heard = bytearray()

        def display():
            c, _ = listen.accept()
            while len(heard) < 24:
                heard.extend(c.recv(4096))
            out = b""
            for n, name in enumerate(offered, 1):
                body = struct.pack("<I", n) + pointer.text(name) + struct.pack("<I", 1)
                out += struct.pack("<IHH", 2, 0, 8 + len(body)) + body
            c.sendall(out + struct.pack("<IHHI", 3, 0, 12, 0))
            while got := c.recv(4096):
                heard.extend(got)
        t = threading.Thread(target=display)
        t.start()
        self.addCleanup(setattr, pointer, "keymap", pointer.keymap)
        pointer.keymap = lambda: b"keys\0"
        p = pointer.Pointer(str(here))                                       # a whole path stays one
        p.move(1.5, -2)
        p.button(True)
        p.press("enter")
        p.scroll(0, 0)                                                       # nothing to say
        p.scroll(1, -2)                                                      # each way in its own frame, or cage stops
        p.close()
        t.join(5)
        said, b = [], bytes(heard)
        while b:
            who, what, size = struct.unpack_from("<IHH", b)
            said.append((who, what, b[8:size]))
            b = b[size:]
        mouse, keys = p.mouse, p.keys
        said, ways = said[:-6], said[-6:]
        self.assertEqual([m[:2] for m in ways], [(mouse, 3), (mouse, 5), (mouse, 4)] * 2)
        self.assertEqual([struct.unpack("<IIi", ways[i][2])[1:] for i in (0, 3)], [(0, -512), (1, 256)])
        self.assertEqual([m[:2] for m in said[-9:]],
                         [(5, 0), (6, 0), (keys, 0), (mouse, 0), (mouse, 4), (mouse, 2), (mouse, 4), (keys, 1), (keys, 1)])
        self.assertEqual(struct.unpack("<Iii", said[-6][2])[1:], (384, -512))
        self.assertEqual(struct.unpack("<III", said[-1][2])[1:], (28, 0))

    def test_aside(self):
        did = []

        class Mouse:
            def __getattr__(self, what):
                return lambda *a: did.append((what, *a))
        for name in ("Pointer", "_kept"):
            self.addCleanup(setattr, pointer, name, getattr(pointer, name))
        pointer.Pointer, pointer._kept = Mouse, None
        dock = shell.Dock()
        dock.program(type("Program", (), {"run": lambda self: did.append("run")})())
        away = [("place", .98, .98), ("place", .999, .999)]
        self.assertEqual(did, [away[0], ("press", "none"), "run", *away])    # never unplugged
        first = pointer._kept

        def gone(*_):
            raise OSError("the display is gone")
        first.place = gone
        self.assertIsNot(pointer.kept(), first)                              # the display started again: a new one
        pointer.Pointer, pointer._kept = gone, None
        pointer.aside()                                                      # without a display: nothing

    def test_without_what_it_needs(self):
        with self.assertRaises(OSError):
            pointer.Pointer(str(pathlib.Path(HOME) / "nobody"))


class WiiRemote(unittest.TestCase):
    """A game said to be for the Wii Remote: a Remote and its Nunchuk in every seat, no GameCube pad."""

    def test_it(self):
        home = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home)
        (home / "info").mkdir()
        (home / "info/avatar.json").write_text('{"controller": "wiimote"}')
        g = dolphin.Dolphin(None, types.SimpleNamespace(home=home), "avatar.rvz", "p-lola", "Avatar")
        g.user = home
        self.assertEqual(g.setup(), [0] * 4)
        self.assertEqual((home / "Config/WiimoteNew.ini").read_text().count("Extension = Nunchuk"), 4)
        self.assertEqual(set(g.buttons.values()), set(dolphin.BUTTONS.values()))       # all the pipe has
        g = dolphin.Dolphin(None, types.SimpleNamespace(home=home), "other.rvz", "p-lola", "Other")
        g.user = home
        self.assertEqual(g.setup(), [6] * 4)
        self.assertNotIn("Source = 1", (home / "Config/WiimoteNew.ini").read_text())


class Picture(unittest.TestCase):
    """60 pictures a second in every GameCube game that has them; the wide picture in those that say so."""

    def test_it(self):
        for info, wide in (("{}", False), ('{"wide": true}', True), ('{"wide": "no"}', False)):
            home = pathlib.Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, home)
            (home / "info").mkdir()
            (home / "info/kart.json").write_text(info)
            g = dolphin.Dolphin(None, types.SimpleNamespace(home=home), "kart.rvz", "p-lola", "Kart")
            g.user = home
            g.setup()
            self.assertEqual("wideScreenHack = True" in (home / "Config/GFX.ini").read_text(), wide)
            own = (home / "GC/SRAM.raw").read_bytes()
            self.assertEqual((len(own), own[21]), (68, 0x40))
            # Its two sums are the ones a console checked: else it goes back to 50.
            self.assertEqual(own[4:8].hex(), "006cff90")


class RightStick(unittest.TestCase):
    """A game whose camera turns the wrong way: its right stick alone is turned round, in that game alone."""

    def lines(self, info):
        home = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home)
        (home / "info").mkdir()
        (home / "info/tak.json").write_text(info)
        g = dolphin.Dolphin(None, types.SimpleNamespace(home=home), "tak.rvz", "p-lola", "Tak")
        g.user = home
        g.setup()
        return (home / "Config/GCPadNew.ini").read_text().splitlines()

    def test_it(self):
        plain = self.lines("{}")
        for invert, ways in (("x", ("Left", "Right")), ("y", ("Up", "Down")), ("xy", ("Up", "Down", "Left", "Right"))):
            got = self.lines('{"invert": "%s"}' % invert)
            self.assertEqual(len(got), len(plain))
            changed = [(a, b) for a, b in zip(plain, got, strict=True) if a != b]
            self.assertEqual([a.split(" =")[0] for a, _ in changed], ["C-Stick/" + w for w in ways] * 4)
            for a, b in changed:
                self.assertEqual(b, a.translate(str.maketrans("+-", "-+")).replace("C+Stick", "C-Stick"))
        for other in ('{"invert": "none"}', '{"invert": ["x"]}', '{"invert": 1}'):
            self.assertEqual(self.lines(other), plain)


class Retro(Scenes, unittest.TestCase):
    def start(self):
        g = self.dock.game = shell.Game(self.dock, None, "fceumm", "game.nes", "p-lola", "Game")
        self.player = play.Player.__new__(play.Player)
        self.player.held, self.player.paused = [0] * 4, False
        stdin = types.SimpleNamespace(write=lambda line: self.player.command(line.split()), flush=lambda: None)
        g.proc, g.state = types.SimpleNamespace(poll=lambda: None, stdin=stdin), "playing"

    def down(self):
        return {n for n in range(4) if self.player.input(n, play.DEVICE_JOYPAD, 0, play.BUTTONS["south"])}


class App(Scenes, unittest.TestCase):
    def start(self):
        self.page, self.held = queue.Queue(), set()
        self.dock.pages.append(self.page)
        self.dock.screen_setAppPad("game")

    def down(self):
        while not self.page.empty():
            e = self.page.get()
            if e["name"] == "maosAppPad":
                player, button, pressed = e["args"]
                self.assertEqual(button, "south")
                (self.held.add if pressed else self.held.discard)(player)
        return set(self.held)


if __name__ == "__main__":
    unittest.main()
