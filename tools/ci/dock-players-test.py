#!/usr/bin/env python3
"""dock-players-test.py: several players, the same in everything the Dock runs.

Each engine (a GameCube game, a retro game, an app) goes through the same
scenes, up to what the game itself receives: someone who comes late, a
controller cut and back, one replaced, the console that does not answer. A
new engine is one more class here. No controller nor game needed.
"""
import importlib.util
import os
import pathlib
import queue
import sys
import tempfile
import types
import unittest

HOME = tempfile.mkdtemp(prefix="maos-players-")
os.environ["HOME"] = HOME
os.environ.pop("XDG_CACHE_HOME", None)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dock"))
import dolphin  # noqa: E402
import pads  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "dock" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shell, play = load("maos_dock", "maos-dock.py"), load("maos_play", "maos-play.py")
SOUTH = 0x130
G8 = {"id": "g8", "name": "G8", "own": True}


class Rule(unittest.TestCase):
    def test_the_same_as_the_consoles(self):
        seats, checked = [], 0
        for line in (ROOT / "tools/ci/seats.tsv").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                seats = []
            elif not line.startswith("#"):
                held, here, want, *own = ([] if w == "-" else w.split(",") for w in line.split("\t"))
                seats = pads.seated(seats, here, held == ["1"], own[0][0] if own else None)
                self.assertEqual(seats, want, line)
                checked += 1
        self.assertGreater(checked, 10)


class Scenes:
    """What every engine must do; down() is who holds the bottom button, as the game gets it."""

    def setUp(self):
        self.dock = shell.Dock(b"k")
        self.pads = self.dock.pads
        self.pads.wanted = []
        self.pads.count([G8])

    def link(self, address):
        """A controller of the Dock's own comes."""
        p = pads.Pad(os.open(os.devnull, os.O_RDONLY), "Wireless Controller", pads.SONY, address, {})
        self.pads.pads["/dev/input/" + address] = p
        self.pads.settle()
        return p

    def push(self, p, on=True):
        self.pads.said(p, p.take(pads.EVENT.pack(0, 0, pads.EV_KEY, SOUTH, int(on))))

    def console(self, i, on=True):
        """The console says a button of its controller, as the link does (Link.run)."""
        args = self.pads.from_console("maosAppPad", [i, "south", on])
        if args is not None:
            self.dock.console_event("maosAppPad", args)

    def test_someone_comes_late(self):
        self.start()
        self.console("g8")
        self.assertEqual(self.down(), {0})
        late = self.link("AA:01")
        self.push(late)
        self.assertEqual(self.down(), {0, 1})
        self.console("g8", False)
        self.assertEqual(self.down(), {1})

    def test_cut_and_back(self):
        one, two = self.link("AA:01"), self.link("AA:02")
        self.start()
        self.push(one)
        self.push(two)
        self.assertEqual(self.down(), {1, 2})
        self.pads.gone("/dev/input/AA:01")
        self.assertEqual(self.down(), {2})                             # nothing stays pushed
        self.push(self.link("AA:01"))
        self.assertEqual(self.down(), {1, 2})                          # its own seat

    def test_another_one_takes_over(self):
        self.pads.count([])
        self.link("AA:01")
        self.start()
        self.pads.gone("/dev/input/AA:01")
        self.push(self.link("AA:02"))
        self.assertEqual(self.down(), {0})

    def test_the_console_does_not_answer(self):
        mine = self.link("AA:01")
        self.start()
        self.dock.recount()                                            # no console to ask: no answer
        self.console("g8")
        self.assertEqual(self.down(), {0})
        self.push(mine)
        self.assertEqual(self.down(), {0, 1})

    def test_the_consoles_own_is_player_1(self):
        self.pads.count([])
        self.pads.wanted = ["console Old name 0", "dock AA:01"]        # an order from before
        mine = self.link("AA:01")
        self.pads.count([G8])                                          # the last to come
        self.assertFalse(self.pads.move("dock AA:01"))
        self.start()
        self.push(mine)
        self.assertEqual(self.down(), {1})
        self.pads.count([])                                            # cut: its seat waits
        self.push(self.link("AA:02"))
        self.assertEqual(self.down(), {1, 2})
        self.pads.count([G8])
        self.console("g8")
        self.assertEqual(self.down(), {0, 1, 2})

    def test_never_two_for_one_player(self):
        self.pads.count([])                                            # not listed (yet)
        mine = self.link("AA:01")
        self.start()
        self.push(mine)
        self.console("g8")
        self.assertEqual(self.down(), {0, 1})
        for old in (0, 5, None, ""):                                   # not said who: nobody's
            self.console(old)
        self.assertEqual(self.down(), {0, 1})

    def test_a_fifth_one_is_nobodys(self):
        own = [self.link(f"AA:0{n}") for n in range(1, 5)]
        self.start()
        for p in own:
            self.push(p)
        self.assertEqual(self.down(), {1, 2, 3})
        self.assertEqual([p["player"] for p in self.pads.players()], [1, 2, 3, 4, 0])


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
