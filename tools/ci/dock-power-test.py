#!/usr/bin/env python3
"""The Kubb asleep, awake and off (dock/power.py): what logind says, heard as
dbus-monitor prints it, with a real game of the player's kind made up here.
Run: python3 tools/ci/dock-power-test.py"""
import importlib.util
import json
import os
import pathlib
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

WORK = pathlib.Path(tempfile.mkdtemp(prefix="maos-power-"))
os.environ["HOME"] = str(WORK)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dock"))
spec = importlib.util.spec_from_file_location("maos_dock", ROOT / "dock/maos-dock.py")
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)
import power  # noqa: E402

BIN = WORK / "bin"
BIN.mkdir()
SAID = WORK / "said"
for name, body in {
        "busctl": f'echo "$5 $6 $7" >> {SAID}\ncase "$5" in CanReboot) echo \'s "no"\';; Can*) echo \'s "yes"\';; esac',
        "systemd-inhibit": f'echo hold >> {SAID}\ncat\necho free >> {SAID}',
        "wlr-randr": f'[ -n "$1" ] && {{ echo "$*" >> {SAID}; [ "$3" = --off ] || echo 1920x1080 > {WORK}/mode; exit; }}\nm=$(cat {WORK}/mode)\n'
                     'echo "DP-1 \\"LG TV\\""\necho "  Modes:"\nfor s in 3840x2160 1920x1080; do\n'
                     '[ $s = $m ] && echo "    $s px, 60.000000 Hz (preferred, current)" || echo "    $s px, 60.000000 Hz"; done',
        "dbus-monitor": f"tail -n +1 -f {WORK}/bus"}.items():
    (BIN / name).write_text("#!/bin/sh\n" + body + "\n")
    (BIN / name).chmod(0o755)
os.environ["PATH"] = f"{BIN}:{os.environ['PATH']}"

PLAYER = """
import sys
print("ready", flush=True)
for line in sys.stdin:
    w = line.split()
    if sys.argv[1] == "frozen": continue
    if w[0] == "frame": print("no-frame", flush=True)
    if w[0] == "save": print("saved", flush=True)
    if w[0] == "quit": break
"""


def signal_text(member, value):
    return f"signal time=1.5 sender=:1.5 -> destination=(null destination) serial=2 path=/org/freedesktop/login1; interface=org.freedesktop.login1.Manager; member={member}\n   boolean {value}\n"


class Server:
    def __init__(self):
        self.running, self.sent = set(), 0

    def backup(self):
        t = threading.Thread(target=self.work, daemon=True)
        t.start()
        return t

    def work(self):
        time.sleep(0.6)                                  # the network takes its time
        self.sent += 1


class PowerTest(unittest.TestCase):
    def setUp(self):
        SAID.write_text("")
        (WORK / "mode").write_text("1920x1080\n")
        (WORK / "bus").write_text("")
        self.dock = shell.Dock()
        self.dock.local = type("Local", (), {"server": Server()})()
        self.events = []
        self.dock.to_pages = lambda name, args: self.events.append((name, json.loads(args[0]) if args else None))
        self.power = self.dock.power

    def tearDown(self):
        if self.dock.game and self.dock.game.proc:
            self.dock.game.proc.kill()
            self.dock.game.proc.wait()
        self.power.release()

    def said(self):
        return SAID.read_text().split("\n")

    def bus(self, member, value):
        with open(WORK / "bus", "a") as f:
            f.write(signal_text(member, value))

    def game(self, how="well"):
        g = shell.Game(self.dock, self.dock.local, "core", "x.nes", "p", "X")
        g.tmp = WORK
        g.given = []
        g.give_back = lambda kind, tmp: g.given.append(kind)
        g.proc = subprocess.Popen([sys.executable, "-c", PLAYER, how], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.dock.game = g

        def run():
            for line in g.proc.stdout:
                g.heard(line.split(), WORK)
            g.tell("ended", **({"error": "frozen"} if g.frozen else {}))
            g.done = True
        threading.Thread(target=run, daemon=True).start()
        self.assertTrue(power.until(g.playing, 5))
        return g

    def test_what_the_system_allows(self):
        self.assertEqual(json.loads(self.dock.bridge("powerOptions", [])), {"screen": True, "reboot": False, "off": True})
        self.assertFalse(self.dock.bridge("power", ["", "reboot"]))
        self.assertFalse(self.dock.bridge("power", ["", "format"]))
        self.assertTrue(self.dock.bridge("power", ["", "screen"]))
        self.assertTrue(power.until(lambda: "Suspend b false" in self.said(), 3))

    def test_asleep_with_a_game_then_awake(self):
        g = self.game()
        threading.Thread(target=self.power.listen, daemon=True).start()
        self.assertTrue(power.until(lambda: "hold" in self.said(), 3))
        self.bus("SessionNew", "true")                   # another signal: nothing
        self.bus("PrepareForSleep", "true")
        self.assertTrue(power.until(lambda: "free" in self.said(), 8))
        self.assertEqual(g.state, "paused")
        self.assertIn("srm", g.given)
        self.assertEqual(self.dock.local.server.sent, 1)
        self.assertIn(("maosScreenOff", None), self.events)
        self.bus("PrepareForSleep", "false")
        self.assertTrue(power.until(lambda: self.said().count("hold") == 2, 3))
        self.assertIn(("maosScreenOn", None), self.events)
        self.assertTrue(power.until(lambda: "--output DP-1 --on --mode 1920x1080" in self.said(), 6))
        self.assertIn("--output DP-1 --off", self.said())
        self.assertTrue(g.menu("resume"))
        self.assertTrue(g.playing())

    def test_a_server_that_does_not_answer_holds_nothing(self):
        self.dock.local.server.work = lambda: time.sleep(30)
        self.game()
        self.power.hold()
        with mock.patch.object(power, "SEND_S", 0.3):
            began = time.monotonic()
            self.power.sleep()
        self.assertLess(time.monotonic() - began, 5)
        self.assertTrue(power.until(lambda: "free" in self.said(), 3))      # the machine may sleep
        self.assertIsNone(self.power.held)

    def test_asleep_in_dolphin(self):
        """It has no "save" to be told: its card is read again. A disk that refuses does not keep the Kubb awake."""
        class Disc:
            done, state, saves = False, "playing", 0

            def pause(self):
                self.state = "paused"

            def save(self):
                self.saves += 1
                if self.saves > 1:
                    raise OSError("full")
        self.dock.game = g = Disc()
        try:
            for n in (1, 2):
                self.power.sleep()
                self.assertEqual((g.state, g.saves, self.dock.local.server.sent), ("paused", n, n))
        finally:
            self.dock.game = None

    def test_a_page_that_crashed_is_started_again(self):
        browser = subprocess.Popen(["sleep", "60"])
        self.addCleanup(browser.kill)
        with mock.patch.object(power, "PAGE_GONE_S", 0), mock.patch.object(power.time, "sleep", lambda s, wait=time.sleep: wait(min(s, 0.05))):
            self.dock.ui_dir, self.dock.pages = WORK, [1]
            self.power.kiosk = lambda: browser.pid if browser.poll() is None else None
            threading.Thread(target=self.power.watch_page, daemon=True).start()
            time.sleep(0.3)
            self.assertIsNone(browser.poll())            # its page is there
            self.dock.pages = []
            self.assertEqual(browser.wait(5), -signal.SIGTERM)

    def test_the_tv_back_in_its_mode(self):
        (WORK / "mode").write_text("3840x2160\n")
        self.assertEqual(self.power.picture(), "3840x2160")
        self.assertIn("--output DP-1 --mode 1920x1080", self.said())
        self.assertIsNone(self.power.picture())          # right: nothing more is asked
        self.assertEqual(len([s for s in self.said() if "--mode" in s]), 1)

    def test_off_ends_the_game_first(self):
        g = self.game()
        self.power.hear(signal_text("PrepareForShutdown", "true").splitlines())
        self.assertTrue(g.done)
        self.assertEqual(self.dock.local.server.sent, 1)

    def test_a_frozen_game_is_left_with_home(self):
        was, shell.FROZEN_S = shell.FROZEN_S, 0.3
        g = self.game("frozen")
        g.pause()
        self.assertTrue(power.until(lambda: g.done, 5))
        shell.FROZEN_S = was
        self.assertEqual(self.events[-1][1]["error"], "frozen")

    def test_systemd_hears_it_while_the_page_answers(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.bind(str(WORK / "notify"))
            s.settimeout(5)
            self.addCleanup(lambda: [os.environ.pop(k) for k in ("NOTIFY_SOCKET", "WATCHDOG_USEC")])
            os.environ.update(NOTIFY_SOCKET=str(WORK / "notify"), WATCHDOG_USEC="90000000")
            srv = shell.ThreadingHTTPServer(("127.0.0.1", 18597), shell.handler(self.dock, 18597))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            threading.Thread(target=self.power.answer, args=(18597,), daemon=True).start()
            self.assertEqual(s.recv(100), b"WATCHDOG=1")
            srv.shutdown()

    def test_the_service_stopped_leaves(self):
        p = subprocess.Popen([sys.executable, str(ROOT / "dock/maos-dock.py"), "--page", "18598"], stdout=subprocess.PIPE, text=True)
        for line in p.stdout:
            if line.startswith("page:"):
                break
        time.sleep(0.5)
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(8), 0)
        p.stdout.close()


if __name__ == "__main__":
    unittest.main()
