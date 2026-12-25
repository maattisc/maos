#!/usr/bin/env python3
"""dock-pads-test.py: the players' order and pairing on the Dock (dock/pads.py, dock/bluetooth.py).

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
PAD, KEYS = "AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02"
a = sys.argv[1:]
if a[:1] == ["info"]:
    pad = a[1] == PAD
    print(f"Device {a[1]} (public)\n\tName: " + ("Wireless Controller" if pad else "Clavier"))
    print("\tIcon: input-" + ("gaming" if pad else "keyboard"))
    print("\tPaired: " + ("yes" if pad and has("paired") else "no"))
    print("\tConnected: " + ("yes" if pad and has("connected") else "no"))
    if has("scan"): print("\tRSSI: -40")
elif a == ["devices", "Paired"]:
    if has("paired"): print(f"Device {PAD} Wireless Controller")
elif a[:1] == ["disconnect"]:
    (d / "connected").unlink()
elif a[:1] == ["remove"]:
    (d / "paired").unlink()
elif a[:1] == ["--agent"]:
    for line in sys.stdin:
        w = line.split()
        if w == ["scan", "on"]:
            (d / "scan").touch(); print(f"[NEW] Device {PAD} Wireless Controller\n[NEW] Device {KEYS} Clavier", flush=True)
        elif w == ["scan", "off"]: (d / "scan").unlink(missing_ok=True)
        elif w[0] == "pair" and not has("refuse"): (d / "paired").touch()
        elif w[0] == "connect" and has("trusted"): (d / "connected").touch()
        elif w[0] == "trust": (d / "trusted").touch()
        elif w == ["quit"]: break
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
        self.dock = types.SimpleNamespace(game=None, app_pad="", count_pads=lambda: None)
        self.pads = self.made()

    def made(self):
        p = pads.Pads(self.dock)
        p.pads = {"/dev/input/event90": pads.Pad(-1, "Wireless Controller", pads.SONY, "AA:01", {}),
                  "/dev/input/event91": pads.Pad(-1, "Wireless Controller", pads.SONY, "AA:02", {})}
        p.count([{"id": "g8", "name": "G8"}])
        return p

    def order(self, p=None):
        return [(o["id"], o["player"]) for o in (p or self.pads).players()]

    def test_the_consoles_first_then_as_chosen_and_remembered(self):
        self.assertEqual(self.order(), [("console g8", 1), ("dock AA:01", 2), ("dock AA:02", 3)])
        self.assertTrue(self.pads.move("dock AA:02"))
        self.assertTrue(self.pads.move("dock AA:02"))
        chosen = [("dock AA:02", 1), ("console g8", 2), ("dock AA:01", 3)]
        self.assertEqual(self.order(), chosen)
        self.assertFalse(self.pads.move("dock AA:02"))                 # already the first
        self.assertFalse(self.pads.move("nobody"))
        self.assertEqual(self.order(self.made()), chosen)              # after a restart
        self.pads.count([])                                            # the console's put away: no empty seat
        self.assertEqual(self.order(), [("dock AA:02", 1), ("dock AA:01", 2)])
        self.pads.count([{"id": "g8", "name": "G8"}])
        self.assertEqual(self.order(), chosen)                         # and back at its place

    def test_forgotten_its_place_goes_too(self):
        self.pads.move("dock AA:02")
        self.pads.forget("aa:02")
        self.assertEqual(self.order(), [("console g8", 1), ("dock AA:01", 2), ("dock AA:02", 3)])
        self.assertNotIn("dock AA:02", self.made().wanted)

    def test_the_consoles_buttons_go_to_its_seat(self):
        self.pads.move("dock AA:01")
        self.assertEqual(self.pads.from_console("maosAppPad", ["g8", "south", True]), [1, "south", True])
        self.assertEqual(self.pads.from_console("maosAppAxes", ["g8", 1, 2, 3, 4, 5, 6]), [1, 1, 2, 3, 4, 5, 6])
        self.assertEqual(self.pads.from_console("maosPad", ["ok"]), ["ok"])
        self.assertIsNone(self.pads.from_console("maosAppPad", [2, "south", True]))
        self.assertEqual(self.pads.player(self.pads.pads["/dev/input/event90"]), 0)

    def test_everyone_keeps_their_place_during_a_game(self):
        self.dock.game = types.SimpleNamespace(done=False)
        last = self.pads.pads["/dev/input/event91"]
        del self.pads.pads["/dev/input/event90"]                       # its battery is empty
        self.pads.settle()
        self.assertEqual(self.pads.player(last), 2)
        self.assertFalse(self.pads.move("dock AA:02"))
        self.pads.pads["/dev/input/event95"] = pads.Pad(-1, "Wireless Controller", pads.SONY, "AA:01", {})
        self.assertEqual(self.order()[1], ("dock AA:01", 2))           # charged: its own seat
        del self.pads.pads["/dev/input/event95"]
        self.dock.game.done = True
        self.assertEqual(self.order(), [("console g8", 1), ("dock AA:02", 2)])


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

    def test_no_bluetooth(self):
        self.bt.here = lambda: False
        self.assertFalse(self.bt.search())
        self.assertEqual(self.bt.list()["bluetooth"], False)


if __name__ == "__main__":
    unittest.main()
