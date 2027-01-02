#!/usr/bin/env python3
"""dock-pads-test.py: the players' order and pairing on the Kubb (dock/pads.py, dock/bluetooth.py).

No controller needed: made-up ones, and a made-up bluetoothctl that behaves
as BlueZ does (a device is "seen" only while a search runs).
"""
import os
import pathlib
import sys
import tempfile
import time
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dock"))
import bluetooth  # noqa: E402
import pads  # noqa: E402
import saves  # noqa: E402

FAKE = r'''#!/usr/bin/env python3
import os, pathlib, sys
d = pathlib.Path(os.environ["FAKE_BT"])
has = lambda f: (d / f).exists()
PAD, KEYS, XBOX, PHONE = ("AA:BB:CC:00:00:0%d" % i for i in (1, 2, 3, 4))
a = sys.argv[1:]
if a[:1] == ["info"] and a[1] in (XBOX, PHONE):
    print("\tName: " + ("Xbox Wireless Controller" if a[1] == XBOX else "Redmi Note 7"))
    print("\tPaired: " + ("yes" if has("xbox-paired") else "no") + "\n\tConnected: " + ("yes" if has("xbox-connected") else "no"))
    if has("scan") and (d / "scan").read_text() == "le": print("\tRSSI: -40")
elif a[:1] == ["info"]:
    pad = a[1] == PAD
    print(f"Device {a[1]} (public)\n\tName: " + ("Wireless Controller" if pad else "Clavier"))
    print("\tIcon: input-" + ("gaming" if pad else "keyboard"))
    print("\tPaired: " + ("yes" if pad and has("paired") else "no"))
    print("\tConnected: " + ("yes" if pad and has("connected") else "no"))
    if has("scan") and (d / "scan").read_text() != "le": print("\tRSSI: -40")
elif a == ["devices", "Paired"]:
    if has("paired"): print(f"Device {PAD} Wireless Controller")
elif a[:1] == ["disconnect"]:
    (d / "connected").unlink()
elif a[:1] == ["remove"]:
    (d / "paired").unlink()
elif a[:1] == ["--agent"]:
    way, asked = "", False
    for line in sys.stdin:
        w = line.split()
        if w[0] == "transport": way = w[1]
        elif w == ["scan", "on"] and way == "le":
            (d / "scan").write_text(way); print(f"[NEW] Device {XBOX} x\n[NEW] Device {PHONE} y", flush=True)
        elif w == ["pair", XBOX]: asked = True
        elif w == ["yes"] and asked: (d / "xbox-paired").touch()
        elif w == ["connect", XBOX]: (d / "xbox-connected").touch()
        elif w == ["scan", "on"]:
            (d / "scan").touch(); print(f"[NEW] Device {PAD} Wireless Controller\n[NEW] Device {KEYS} Clavier", flush=True)
        elif w == ["scan", "off"]: (d / "scan").unlink(missing_ok=True)
        elif w[0] == "pair" and not has("refuse"): (d / "paired").touch()
        elif w[0] == "connect" and has("trusted"): (d / "connected").touch()
        elif w[0] == "trust": (d / "trusted").touch()
        elif w == ["quit"]:
            (d / "quit").touch(); break
'''


def wait(what, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not what():
        time.sleep(0.05)
    return what()


class Order(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        saves.HOME = pathlib.Path(self.tmp.name) / "maos-dock"
        self.dock = types.SimpleNamespace(game=None, app_pad="")
        self.pads = self.made()

    def made(self):
        p = pads.Pads(self.dock)
        p.pads = {"/dev/input/event90": pads.Pad(-1, "Wireless Controller", pads.SONY, "AA:01", {}),
                  "/dev/input/event91": pads.Pad(-1, "Wireless Controller", pads.SONY, "AA:02", {})}
        return p

    def order(self, p=None):
        return [(o["id"], o["player"]) for o in (p or self.pads).players()]

    def test_as_chosen_and_remembered(self):
        self.assertEqual(self.order(), [("dock AA:01", 1), ("dock AA:02", 2)])
        self.assertTrue(self.pads.move("dock AA:02"))
        chosen = [("dock AA:02", 1), ("dock AA:01", 2)]
        self.assertEqual(self.order(), chosen)
        self.assertFalse(self.pads.move("dock AA:02"))                 # already the first
        self.assertFalse(self.pads.move("nobody"))
        self.assertEqual(self.order(self.made()), chosen)              # after a restart
        away = self.pads.pads.pop("/dev/input/event91")                # put away: no empty seat
        self.assertEqual(self.order(), [("dock AA:01", 1)])
        self.pads.pads["/dev/input/event91"] = away
        self.assertEqual(self.order(), chosen)                         # and back at its place

    def test_forgotten_its_place_goes_too(self):
        self.pads.move("dock AA:02")
        self.pads.forget("aa:02")
        self.assertEqual(self.order(), [("dock AA:01", 1), ("dock AA:02", 2)])
        self.assertNotIn("dock AA:02", self.made().wanted)

    def test_everyone_keeps_their_place_during_a_game(self):
        self.dock.game = types.SimpleNamespace(done=False)
        last = self.pads.pads["/dev/input/event91"]
        self.pads.settle()
        del self.pads.pads["/dev/input/event90"]                       # its battery is empty
        self.pads.settle()
        self.assertEqual(self.pads.player(last), 1)
        self.assertFalse(self.pads.move("dock AA:02"))
        self.pads.pads["/dev/input/event95"] = pads.Pad(-1, "Wireless Controller", pads.SONY, "AA:01", {})
        self.assertEqual(self.order()[0], ("dock AA:01", 1))           # charged: its own seat
        del self.pads.pads["/dev/input/event95"]
        self.dock.game.done = True
        self.assertEqual(self.order(), [("dock AA:02", 1)])

    def test_square_held_and_what_closes_a_menu(self):
        said, gaming = [], [False]
        self.dock.button, self.dock.in_game = lambda name, args: said.append(args), lambda: gaming[0]
        p = self.pads.pads["/dev/input/event90"]
        self.pads.settle()

        def key(code, value):
            self.pads.said(p, p.take(pads.EVENT.pack(0, 0, pads.EV_KEY, code, value)))
        square, options = (next(k for k, b in p.keys.items() if b == w) for w in ("west", "start"))
        key(square, 1)
        for _ in range(2):
            p.again = 0
            self.pads.repeat()
        key(square, 0)
        p.again = 0
        self.pads.repeat()
        self.assertEqual(said, [["erase"]] * 3)
        key(options, 1)                                                # it closes the menu: not the game's
        gaming[0] = True
        self.pads.said(p, [])
        self.assertNotIn([0, "start", True], said)
        key(options, 0)
        key(options, 1)
        self.assertEqual(said[-1], [0, "start", True])

    def test_the_words_offered(self):
        """A trigger that is no button (Xbox), while writing only, and not the one held since the game."""
        said = []
        self.dock.button, self.dock.in_game = lambda name, args: said.append(args), lambda: False
        p = self.pads.pads["/dev/input/event90"]
        p.ranges, p.triggers = {2: (0, 255), 5: (0, 255)}, (2, 5)

        def pull(code, value):
            self.pads.said(p, p.take(pads.EVENT.pack(0, 0, pads.EV_ABS, code, value)))
        pull(2, 255)
        self.dock.game = types.SimpleNamespace(done=False, typing=True)
        pull(2, 250)
        self.assertEqual(said, [])
        for v in (0, 255, 250):
            pull(2, v)
        pull(5, 255)
        self.assertEqual(said, [["word1"], ["word3"]])


class Pairing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = pathlib.Path(self.tmp.name)
        (self.d / "bluetoothctl").write_text(FAKE)
        (self.d / "bluetoothctl").chmod(0o755)
        path = os.environ["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        os.environ.update(FAKE_BT=str(self.d), PATH=f"{self.d}:{path}")
        self.told = []
        self.bt = bluetooth.Bluetooth(self.told.append)
        self.bt.here = lambda: True

    def test_search_pair_forget(self):
        pad = "AA:BB:CC:00:00:01"
        self.assertFalse(self.bt.pair(pad))                            # not found by a search
        self.assertTrue(self.bt.search())
        self.assertTrue(wait(lambda: "found" in self.told))
        self.assertEqual(self.bt.list(), {"bluetooth": True, "searching": True, "paired": [],
                                          "found": [{"name": "Wireless Controller", "address": pad, "pairing": False}]})
        self.assertTrue(self.bt.pair(pad))                             # the search ends, the pairing begins
        self.assertTrue(self.bt.list()["found"][0]["pairing"])
        self.assertTrue(wait(lambda: "paired" in self.told, 12), self.told)
        self.assertEqual(self.told, ["searching", "found", "done", "paired"])
        self.assertTrue((self.d / "connected").exists())
        self.assertEqual(self.bt.list(), {"bluetooth": True, "searching": False, "found": [],
                                          "paired": [{"name": "Wireless Controller", "address": pad, "connected": True}]})
        self.assertTrue(self.bt.disconnect(pad))                       # off, still paired
        self.assertEqual(self.bt.list()["paired"], [{"name": "Wireless Controller", "address": pad, "connected": False}])
        self.assertFalse(self.bt.disconnect(pad))                      # already off
        self.assertFalse(self.bt.disconnect("AA:BB:CC:00:00:02"))
        self.assertFalse(self.bt.forget("AA:BB:CC:00:00:02"))          # not one of ours
        self.assertFalse(self.bt.forget("x; reboot"))
        self.assertTrue(self.bt.forget(pad))
        self.assertEqual(self.bt.list()["paired"], [])

    def test_an_xbox_controller_by_low_energy(self):
        xbox = "AA:BB:CC:00:00:03"
        was, bluetooth.TURNS = bluetooth.TURNS, ((bluetooth.CLASSIC, 1), (bluetooth.LOW, 3), (bluetooth.CLASSIC, 1))
        self.addCleanup(setattr, bluetooth, "TURNS", was)
        self.assertTrue(self.bt.search())
        self.assertTrue(wait(lambda: xbox in self.bt.found, 10))
        self.assertTrue(wait(lambda: not self.bt.searching, 10))
        self.assertEqual(set(self.bt.found), {"AA:BB:CC:00:00:01", xbox})     # not the phone: classic only
        self.assertEqual(self.bt.low, {xbox})
        (self.d / "quit").unlink()                                     # the search's own
        read, was_read = [], bluetooth.read_here
        self.addCleanup(setattr, bluetooth, "read_here", was_read)

        def buttons(a):                                                # read a little after, if still open
            read.append((a, (self.d / "quit").exists()))
            return len(read) > 3
        bluetooth.read_here = buttons
        self.assertTrue(self.bt.pair(xbox))
        self.assertTrue(wait(lambda: "paired" in self.told, 12), self.told)
        self.assertEqual(read, [(xbox, False)] * 4)                    # held open until then
        self.assertFalse((self.d / "xbox-connected").exists())         # no "connect" in the middle of it

    def test_an_xbox_controllers_buttons(self):
        ranges = {0: (0, 65535), 1: (0, 65535), 2: (0, 65535), 5: (0, 65535), 9: (0, 1023), 10: (0, 1023)}
        p = pads.Pad(-1, "Xbox Wireless Controller", 0x045E, "AA:03", ranges)
        self.assertEqual([p.keys[k] for k in (0x130, 0x131, 0x133, 0x134, 0x13C, 0xAC)], ["south", "east", "west", "north", "home", "home"])
        self.assertEqual((p.right, p.triggers), ((2, 5), (10, 9)))

    def test_no_bluetooth(self):
        self.bt.here = lambda: False
        self.assertFalse(self.bt.search())
        self.assertEqual(self.bt.list()["bluetooth"], False)


if __name__ == "__main__":
    unittest.main()
