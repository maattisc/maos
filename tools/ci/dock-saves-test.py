#!/usr/bin/env python3
"""The Kubb never loses a save (dock/saves.py), nor a GameCube game's (dock/dolphin.py):
a disk that cannot read or write; a made-up Dolphin that writes its memory
card. Run: python3 tools/ci/dock-saves-test.py"""
import hashlib
import importlib.util
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile

HOME = tempfile.mkdtemp(prefix="maos-saves-")
os.environ["HOME"] = HOME
os.environ.pop("XDG_CACHE_HOME", None)
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "dock"))
import dolphin  # noqa: E402
import saves  # noqa: E402
import soh  # noqa: E402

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


class Local:
    def __init__(self):
        self.home = pathlib.Path(HOME)
        self.saves, self.broken, self.full = {}, False, False

    def rom(self, rom):
        return pathlib.Path(HOME) / rom

    def read(self, *what):
        if self.broken:
            raise OSError("not readable")
        data = self.saves.get(what)
        return None if data is None else (data, None)

    def put(self, kind, core, rom, profile, data):
        if self.full:
            raise OSError("no space left")
        self.saves[(kind, core, rom, profile)] = data
        return True


class Dock:
    def __init__(self):
        self.told = []

    def to_pages(self, name, args):
        self.told.append(args[0])


class SavesTest(unittest.TestCase):
    def setUp(self):
        for d in (saves.HOME, dolphin.USER):
            dolphin.shutil.rmtree(d, ignore_errors=True)
        dolphin.USER.mkdir(parents=True)
        self.local, self.dock = Local(), Dock()

    def play(self, wrote=None, last="0.3", wait=True):
        (dolphin.USER / "last").write_text(last)
        f = dolphin.USER / "write"
        f.write_bytes(wrote) if wrote else f.unlink(missing_ok=True)
        g = dolphin.Dolphin(self.dock, self.local, "game.rvz", "p-lola", "Game")
        t = threading.Thread(target=g.run, daemon=True)
        t.start()
        if wait:
            t.join(20)
            self.assertTrue(g.done)
        return g

    def kept(self):
        return [f.read_bytes() for f in saves.KEPT.glob("*")]

    def card(self):
        return dolphin.unpack(self.local.saves[WHAT])["EUR/01-GAME.gci"]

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

    def test_a_wii_games_files(self):
        """Its own files in the Wii's memory, folders and empty ones too; nothing outside of it."""
        what = {"Wii/00010004/524d4350/rksys.dat": b"licence", "Wii/00010004/524d4350/ghosts/a.bin": b"ghost", "Wii/00010004/524d4350/ghosts/none": b""}
        self.assertTrue(dolphin.whole(what))
        self.assertFalse(dolphin.whole({"Wii/00010004/524d4350/rksys.dat": b""}))
        self.local.saves[WHAT] = dolphin.pack(dict(what, **{"Wii/00010004/524d4350/../../x": b"no", "Wii/00010000/../x": b"no"}))
        saves.write(dolphin.WII / "title/00010000/52414145/data/other", b"another game's")
        g = self.play(last="14", wait=False)
        self.until(lambda: g.proc)
        self.assertEqual(dolphin.cards(), what)
        self.assertEqual((dolphin.USER / "Wii/title/00010004/524d4350/data/ghosts/a.bin").read_bytes(), b"ghost")
        conf = dolphin.WII / "shared2/sys/SYSCONF"
        self.assertEqual((conf.stat().st_size, conf.read_bytes()[10:19]), (0x4000, b"\x66IPL.LNG\3"))
        saves.write(dolphin.WII / "title/00010004/524d4350/data/rksys.dat", b"a cup won")
        self.until(lambda: dolphin.unpack(self.local.saves[WHAT])["Wii/00010004/524d4350/rksys.dat"] == b"a cup won", 14)
        g.proc.kill()
        self.until(lambda: g.done)

    def test_its_card_is_saved_and_comes_again(self):
        self.play(b"one")
        self.assertEqual(self.card(), b"one")
        self.play()
        self.assertEqual(self.seen(), b"one")
        self.assertFalse(dolphin.OUT.exists())

    def test_saved_while_playing(self):
        g = self.play(b"one", last="14", wait=False)
        self.until(lambda: WHAT in self.local.saves)
        self.assertFalse(g.done)
        g.proc.kill()

    def test_the_shell_stops_during_the_game(self):
        self.play(b"one")
        saves.write(dolphin.OUT, dolphin.json.dumps({"rom": "game.rvz", "profile": "p-lola",
                                                     "look": dolphin.look({"EUR/01-GAME.gci": b"one"})}).encode())
        (dolphin.USER / "GC/EUR/Card A/01-GAME.gci").write_bytes(b"two")
        self.play()                                       # another start: found first
        self.assertEqual(self.seen(), b"two")
        self.assertEqual(self.card(), b"two")

    def test_a_save_that_cannot_be_read_is_not_none(self):
        self.play(b"one")
        self.local.broken = True
        self.play(b"new game")
        self.local.broken = False
        self.assertEqual(self.card(), b"one")
        self.assertIn("ne peut pas", self.dock.told[-1])

    def test_a_spoilt_save_is_left_alone(self):
        self.local.saves[WHAT] = b"not a zip"
        self.play(b"new game")
        self.assertEqual(self.local.saves[WHAT], b"not a zip")

    # -- the rule, for every game --
    def test_a_full_disk_loses_nothing(self):
        self.play(b"one")
        self.local.full = True
        self.play(b"two")
        self.assertEqual(self.card(), b"one")
        self.assertEqual([dolphin.unpack(k)["EUR/01-GAME.gci"] for k in self.kept()], [b"two"])      # aside, not lost

    def test_told_and_tried_again(self):
        self.play(b"one")
        self.local.full = True
        g = self.play(b"two", last="18", wait=False)
        self.until(lambda: g.failed is not None)
        self.until(lambda: len(self.kept()) == 1)
        self.local.full = False                           # room again: by itself, during the game
        self.until(lambda: self.card() == b"two", 14)
        self.assertEqual(len(self.kept()), 1)             # put aside once
        g.proc.kill()
        self.until(lambda: g.done)
        self.assertNotIn("error", dolphin.json.loads(self.dock.told[-1]))

    def test_told_at_the_end_and_found_again(self):
        self.play(b"one")
        self.local.full = True
        self.play(b"two")
        self.assertIn("Sauvegarde impossible", self.dock.told[-1])
        self.local.full = False
        self.play()                                       # the next start: the console's, at last
        self.assertEqual((self.seen(), self.card()), (b"two", b"two"))

    def test_a_retro_game_too(self):
        what = ("srm", "fceumm", "x.nes", "p-lola")
        g = shell.Game(self.dock, self.local, "fceumm", "x.nes", "p-lola", "X")
        tmp = pathlib.Path(tempfile.mkdtemp(dir=HOME))
        (tmp / "x.srm").write_bytes(b"on the TV")
        self.assertTrue(g.give_back("srm", tmp))
        self.assertEqual(self.local.saves[what], b"on the TV")
        self.local.full = True
        (tmp / "x.srm").write_bytes(b"later")
        self.assertIs(g.give_back("srm", tmp), False)
        self.assertEqual(self.kept(), [b"later"])

    def test_a_save_is_confirmed_once_the_console_has_it(self):
        g = shell.Game(self.dock, self.local, "fceumm", "x.nes", "p-lola", "X")
        tmp, said = pathlib.Path(tempfile.mkdtemp(dir=HOME)), []
        g.send, g.state = said.append, "playing"
        (tmp / "x.srm").write_bytes(b"one")
        g.heard(["saved"], tmp)                           # kept now and then: not a word
        self.assertEqual(said, [])
        (tmp / "x.srm").write_bytes(b"two")
        g.heard(["saved", "new"], tmp)
        self.local.full = True
        (tmp / "x.srm").write_bytes(b"three")
        g.heard(["saved"], tmp)
        self.assertEqual(said, ["notice saved", "notice failed"])
        # Paused just after: with the menu. The menu's own save too says the truth.
        self.local.full = False
        g.state = "pausing"
        g.heard(["saved", "new"], tmp)
        g.heard(["no-frame"], tmp)
        told = dolphin.json.loads(self.dock.told[-1])
        self.assertEqual((told["state"], told["state_saved"], told["save_failed"]), ("paused", True, False))
        (tmp / "x.state").write_bytes(b"state")
        self.local.full = True
        g.heard(["state-saved"], tmp)
        told = dolphin.json.loads(self.dock.told[-1])
        self.assertEqual((told["state_saved"], told["save_failed"], told["has_state"]), (False, True, False))


SHIP_RUNS = """#!/bin/sh
echo "$SDL_VIDEODRIVER $*" >> "$HOME/ship-runs"
if [ "$SDL_VIDEODRIVER" = offscreen ]; then cp "$HOME/made.zip" "$SHIP_HOME/oot.o2r"; exec sleep 30; fi
mkdir -p "$SHIP_HOME/Save"; cat "$SHIP_HOME"/Save/file1.sav > "$HOME/ship-seen" 2>/dev/null
echo '{"language": 2}' > "$SHIP_HOME/Save/global.sav"
[ -f "$HOME/ship-write" ] && cp "$HOME/ship-write" "$SHIP_HOME/Save/file1.sav"
exec sleep 0.3
"""


class ShipTest(unittest.TestCase):
    """Ocarina of Time at 60 pictures a second (dock/soh.py): which game, made ready once, its saves."""

    WHAT = ("srm", "soh", "zelda.z64", "p-lola")

    def setUp(self):
        for d in (saves.HOME, soh.USER, soh.CACHE):
            shutil.rmtree(d, ignore_errors=True)
        for f in ("ship-runs", "ship-seen", "ship-write"):
            (pathlib.Path(HOME) / f).unlink(missing_ok=True)
        self.local, self.dock, self.lent = Local(), Dock(), []
        self.dock.pads = types.SimpleNamespace(lend=self.lent.append)
        game = bytes(0x20) + soh.TITLE + b"the game"
        (pathlib.Path(HOME) / "zelda.z64").write_bytes(game)
        with zipfile.ZipFile(pathlib.Path(HOME) / "made.zip", "w") as z:
            z.writestr("version", b"1")
        was = soh.GAMES
        soh.GAMES = {hashlib.sha1(game).hexdigest()}
        self.addCleanup(setattr, soh, "GAMES", was)
        elf = soh.CACHE / f"soh-{soh.VERSION}/usr/bin/soh.elf"
        elf.parent.mkdir(parents=True)
        elf.write_text(SHIP_RUNS)
        elf.chmod(0o755)

    def play(self, wrote=None):
        f = pathlib.Path(HOME) / "ship-write"
        f.write_bytes(wrote) if wrote else f.unlink(missing_ok=True)
        g = soh.Soh(self.dock, self.local, "zelda.z64", "p-lola", "Zelda")
        g.run()
        self.assertEqual((g.done, g.state), (True, "ended"))
        return dolphin.json.loads(self.dock.told[-1]).get("error")

    def runs(self):
        return [r.split()[0] for r in (pathlib.Path(HOME) / "ship-runs").read_text().splitlines()]

    def test_which_game(self):
        self.assertTrue(soh.plays(self.local, "zelda.z64"))
        (pathlib.Path(HOME) / "other.z64").write_bytes(bytes(0x20) + soh.TITLE + b"another edition")
        for other in ("other.z64", "none.z64", "zelda.rvz"):
            self.assertFalse(soh.plays(self.local, other))

    def test_made_ready_once_and_saved(self):
        self.assertIsNone(self.play())
        self.assertNotIn(self.WHAT, self.local.saves)                    # nothing begun: nothing to keep
        self.assertIsNone(self.play(b'{"hearts": 3}'))
        self.assertEqual(self.runs(), ["offscreen", "x11", "x11"])
        self.assertEqual(self.lent, [True, False] * 2)
        self.assertIsNone(self.play())
        self.assertEqual((pathlib.Path(HOME) / "ship-seen").read_bytes(), b'{"hearts": 3}')
        self.assertFalse(soh.Soh.out.exists())
        # Another profile: not this one's game.
        soh.Soh(self.dock, self.local, "zelda.z64", "p-zoe", "Zelda").run()
        self.assertEqual((pathlib.Path(HOME) / "ship-seen").read_bytes(), b"")

    def test_the_emulators_save_is_kept(self):
        self.local.saves[self.WHAT] = b"raw" * 100
        self.assertIsNone(self.play(b'{"hearts": 3}'))
        self.assertEqual([f.read_bytes() for f in saves.KEPT.glob("*")], [b"raw" * 100])
        self.assertTrue(zipfile.is_zipfile(dolphin.io.BytesIO(self.local.saves[self.WHAT])))

    def test_a_damaged_save(self):
        self.play(b'{"hearts": 3}')
        good = self.local.saves[self.WHAT]
        self.play(b'{"hearts": ')                                        # cut short: aside, the good one stays
        self.assertEqual(self.local.saves[self.WHAT], good)
        self.assertEqual(len(list(saves.KEPT.glob("*.damaged"))), 1)

    def test_cut_short(self):
        saves.write(soh.USER / "Save/file1.sav", b'{"hearts": 4}')
        saves.write(soh.Soh.out, dolphin.json.dumps({"rom": "zelda.z64", "profile": "p-lola", "look": ""}).encode())
        dolphin.recover(self.local, soh.Soh)
        with zipfile.ZipFile(dolphin.io.BytesIO(self.local.saves[self.WHAT])) as z:
            self.assertEqual(z.read("file1.sav"), b'{"hearts": 4}')

    def test_its_own_settings_stay(self):
        soh.settings()
        f = soh.USER / "shipofharkinian.json"
        mine = dolphin.json.loads(f.read_text())
        mine["CVars"]["gSettings"].update(Controllers={"A": 1}, InterpolationFPS=20)
        f.write_text(dolphin.json.dumps(mine))
        soh.settings()
        got = dolphin.json.loads(f.read_text())["CVars"]["gSettings"]
        self.assertEqual((got["Controllers"], got["InterpolationFPS"], got["Languages"]), ({"A": 1}, 60, 2))
        f.write_text("{")
        soh.settings()
        self.assertEqual(dolphin.json.loads(f.read_text())["CVars"]["gSettings"]["Languages"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
