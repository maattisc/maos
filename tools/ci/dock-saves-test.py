#!/usr/bin/env python3
"""The Dock never loses a save (dock/saves.py), nor a GameCube game's (dock/dolphin.py):
a made-up console that leaves, cannot read, or was played meanwhile; a made-up Dolphin
that writes its memory card. Run: python3 tools/ci/dock-saves-test.py"""
import importlib.util
import os
import pathlib
import socket
import sys
import tempfile
import threading
import time
import unittest

HOME = tempfile.mkdtemp(prefix="maos-saves-")
os.environ["HOME"] = HOME
os.environ.pop("XDG_CACHE_HOME", None)
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "dock"))
import dolphin  # noqa: E402
import saves  # noqa: E402

spec = importlib.util.spec_from_file_location("maos_dock", ROOT / "dock/maos-dock.py")
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)

FAKE = pathlib.Path(HOME) / "dolphin"
FAKE.write_text("""#!/bin/sh
while [ "$1" != -u ]; do shift; done
d="$2/GC/EUR/Card A"; mkdir -p "$d"
cat "$d"/*.gci > "$2/seen" 2>/dev/null
[ -f "$2/write" ] && cp "$2/write" "$d/01-GAME.gci"
exec sleep "$(cat "$2/last" 2>/dev/null || echo 0.3)"
""")
FAKE.chmod(0o755)
dolphin.DOLPHIN = str(FAKE)
WHAT = ("srm", "dolphin", "game.rvz", "p-lola")


class Console:
    local = False

    def __init__(self, disc=b""):
        self.disc, self.saves, self.here, self.broken, self.reads = disc, {}, True, False, []

    def send(self, msg):
        if not self.here:
            raise OSError("gone")

    def read(self, *what, progress=None):
        self.send(None)
        if self.broken:
            raise OSError("the console could not read it")
        data = self.saves.get(what)
        return None if data is None else (data, None)

    def put(self, kind, core, rom, profile, data):
        if self.here:
            self.saves[(kind, core, rom, profile)] = data
        return self.here

    def piece(self, kind, core, rom, profile, offset):
        self.send(None)
        self.reads.append(offset)
        return (self.disc[offset:offset + 1000], len(self.disc)) if self.disc else None


class Dock:
    def __init__(self):
        self.told = []

    def to_pages(self, name, args):
        self.told.append(args[0])


class SavesTest(unittest.TestCase):
    def setUp(self):
        for d in (saves.HOME, dolphin.USER, dolphin.COPIES):
            dolphin.shutil.rmtree(d, ignore_errors=True)
        dolphin.USER.mkdir(parents=True)
        self.console, self.dock = Console(os.urandom(5500)), Dock()

    def play(self, wrote=None, console=None, last="0.3", wait=True):
        (dolphin.USER / "last").write_text(last)
        f = dolphin.USER / "write"
        f.write_bytes(wrote) if wrote else f.unlink(missing_ok=True)
        g = dolphin.Dolphin(self.dock, console or self.console, "game.rvz", "p-lola", "Game")
        t = threading.Thread(target=g.run, daemon=True)
        t.start()
        if wait:
            t.join(20)
            self.assertTrue(g.done)
        return g

    def kept(self):
        return [f.read_bytes() for f in saves.KEPT.glob("*")]

    def card(self):
        return dolphin.unpack(self.console.saves[WHAT])["EUR/01-GAME.gci"]

    def seen(self):
        return (dolphin.USER / "seen").read_bytes()

    def until(self, what, limit=12):
        end = time.time() + limit
        while not what() and time.time() < end:
            time.sleep(0.05)
        self.assertTrue(what())

    # -- a GameCube game --
    def test_a_card_cut_short_is_not_whole(self):
        good = bytes(56) + (2).to_bytes(2, "big") + bytes(6) + bytes(2 * 8192)
        self.assertTrue(dolphin.whole({"EUR/a.gci": good}))
        self.assertFalse(dolphin.whole({"EUR/a.gci": good, "EUR/b.gci": good[:-100]}))
        self.assertFalse(dolphin.whole({"EUR/a.gci": b""}))

    def test_its_card_goes_back_and_comes_again(self):
        self.play(b"one")
        self.assertEqual(self.card(), b"one")
        self.play()
        self.assertEqual(self.seen(), b"one")
        self.assertFalse(dolphin.OUT.exists())

    def test_sent_while_playing(self):
        g = self.play(b"one", last="14", wait=False)
        self.until(lambda: WHAT in self.console.saves)
        self.assertFalse(g.done)
        g.proc.kill()

    def test_the_console_leaves_during_the_game(self):
        self.play(b"one")
        g = self.play(b"two", last="2", wait=False)
        self.until(g.playing)
        self.console.here = False
        self.until(lambda: g.done)
        self.assertEqual(self.card(), b"one")
        self.console.here = True
        saves.settle(self.console)
        self.assertEqual(self.card(), b"two")
        self.assertEqual(list(saves.OWED.glob("*/*/*")), [])

    def test_the_dock_stops_during_the_game(self):
        self.play(b"one")
        base = saves.mark(self.console.saves[WHAT])
        saves.write(dolphin.OUT, dolphin.json.dumps({"rom": "game.rvz", "profile": "p-lola", "base": base,
                                                     "look": dolphin.look({"EUR/01-GAME.gci": b"one"})}).encode())
        (dolphin.USER / "GC/EUR/Card A/01-GAME.gci").write_bytes(b"two")
        self.play()                                       # another start: found first
        self.assertEqual(self.seen(), b"two")
        self.assertEqual(self.card(), b"two")

    def test_a_save_that_cannot_be_read_is_not_none(self):
        self.play(b"one")
        self.console.broken = True
        self.play(b"new game")
        self.console.broken = False
        self.assertEqual(self.card(), b"one")
        self.assertIn("ne peut pas", self.dock.told[-1])

    def test_a_spoilt_save_is_left_alone(self):
        self.console.saves[WHAT] = b"not a zip"
        self.play(b"new game")
        self.assertEqual(self.console.saves[WHAT], b"not a zip")

    def test_the_copy_goes_on_from_where_it_stopped(self):
        g = dolphin.Dolphin(self.dock, self.console, "game.rvz", "p-lola", "Game")
        real = self.console.piece

        def piece(*a):
            if a[-1] >= 3000:
                g.pause()                                 # Home, during the copy
            return real(*a)
        self.console.piece = piece
        g.run()
        self.assertIsNone(g.proc)
        self.console.piece, self.console.reads = real, []
        self.play()
        self.assertEqual(self.console.reads, [0, 4000, 5000])
        self.assertEqual((dolphin.COPIES / "game.rvz").read_bytes(), self.console.disc)
        self.console.reads = []
        self.play()
        self.assertEqual(self.console.reads, [0])
        self.console.disc = os.urandom(5500)              # another disc under the same name
        self.play()
        self.assertEqual((dolphin.COPIES / "game.rvz").read_bytes(), self.console.disc)
        dolphin.tidy({"game.rvz"})
        self.assertTrue((dolphin.COPIES / "game.rvz").exists())
        dolphin.tidy(set())
        self.assertFalse((dolphin.COPIES / "game.rvz").exists())

    # -- the rule, for every game --
    def game(self, base):
        g = shell.Game(self.dock, self.console, "fceumm", "x.nes", "p-lola", "X")
        g.marks["srm"] = base
        tmp = pathlib.Path(tempfile.mkdtemp(dir=HOME))
        (tmp / "x.srm").write_bytes(b"from the TV")
        return g, tmp

    def test_a_link_that_ends_answers_at_once(self):
        """Not a minute later: a save asked for then is kept while there is still power."""
        here, there = socket.socketpair()
        self.dock.console_gone = lambda console: None
        link = shell.Console(self.dock, here, here.makefile("r"))
        threading.Thread(target=link.run, daemon=True).start()
        start, got = time.time(), []
        waiting = threading.Thread(target=lambda: got.append(link.put("srm", "c", "r", "p", b"x")))
        waiting.start()                                   # asked before it left
        time.sleep(0.3)
        there.close()
        waiting.join(5)
        self.assertEqual(got, [False])
        self.until(lambda: not link.open)
        self.assertFalse(link.put("srm", "c", "r", "p", b"x"))    # and after
        self.assertLess(time.time() - start, 3)

    def test_a_game_saved_as_the_console_leaves(self):
        what = ("srm", "fceumm", "x.nes", "p-lola")
        self.console.saves[what] = b"old"
        g, tmp = self.game(saves.mark(b"old"))
        self.console.here = False
        self.assertFalse(g.give_back("srm", tmp))
        with self.assertRaises(OSError):
            saves.settle(self.console)                    # still away: still kept
        self.console.here = True
        saves.settle(self.console)
        self.assertEqual(self.console.saves[what], b"from the TV")

    def test_played_on_the_console_meanwhile(self):
        what = ("srm", "fceumm", "x.nes", "p-lola")
        g, tmp = self.game(saves.mark(b"old"))
        self.console.here = False
        g.give_back("srm", tmp)
        self.console.here = True
        self.console.saves[what] = b"played in hand since"
        saves.settle(self.console)
        self.assertEqual(self.console.saves[what], b"played in hand since")
        self.assertEqual(self.kept(), [b"from the TV"])   # aside, not lost


if __name__ == "__main__":
    unittest.main(verbosity=2)
