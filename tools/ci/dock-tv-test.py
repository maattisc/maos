#!/usr/bin/env python3
"""dock-tv-test.py: a TV that is off does not get the console (tools/dock/tv_on.py). No TV needed."""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "dock"))
import tv_on  # noqa: E402

TV = "192.0.2.7"


class Tv(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = pathlib.Path(tmp.name) / "tv"
        self.now, self.home, self.lit, self.ip = 1000.0, True, False, TV
        self.addCleanup(setattr, tv_on, "answers", tv_on.answers)
        self.addCleanup(setattr, tv_on, "search", tv_on.search)
        tv_on.answers = lambda ip: self.lit and ip == self.ip
        tv_on.search = lambda: self.ip if self.lit else ""

    def made(self, known=True):
        if known:
            self.file.write_text(TV + "\n")
        return tv_on.TvOn(str(self.file), lambda: self.home, lambda: self.now)

    def wait(self, tv, seconds):
        for _ in range(int(seconds / tv_on.LOOK_S)):
            self.now += tv_on.LOOK_S
            tv.look()

    def test_a_tv_never_seen_counts_as_on(self):
        tv = self.made(known=False)
        self.wait(tv, 60)
        self.assertTrue(tv.on())
        self.lit = True
        self.wait(tv, 5)
        self.assertEqual(self.file.read_text().strip(), TV)            # known from now on
        self.lit = False
        self.wait(tv, 30)
        self.assertFalse(tv.on())

    def test_off_at_start_then_on_then_off(self):
        tv = self.made()
        self.assertFalse(tv.on())                                      # not looked yet
        self.wait(tv, 60)
        self.assertFalse(tv.on())
        tv.plugged()                                                   # the cable, at once
        self.assertTrue(tv.on())
        self.wait(tv, 15)
        self.lit = True
        self.wait(tv, 300)
        self.assertTrue(tv.on())
        self.lit = False
        self.wait(tv, 5)
        self.assertTrue(tv.on())                                       # one miss is nothing
        self.wait(tv, 20)
        self.assertFalse(tv.on())

    def test_on_at_start(self):
        self.lit = True
        tv = self.made()
        self.wait(tv, 5)
        self.assertTrue(tv.on())

    def test_after_the_console(self):
        self.lit = True
        tv = self.made()
        self.wait(tv, 5)
        self.home = False                                              # on the console's network
        self.wait(tv, 600)
        self.lit = False
        self.home = True
        self.wait(tv, 5)
        self.assertFalse(tv.on())                                      # turned off meanwhile

    def test_no_home_network_counts_as_on(self):
        self.home = False
        tv = self.made()
        self.wait(tv, 30)
        self.assertFalse(tv.on())                                      # it may be coming
        self.wait(tv, 30)
        self.assertTrue(tv.on())

    def test_another_address(self):
        self.lit, self.ip = True, "192.0.2.9"
        tv = self.made()
        self.wait(tv, 5)
        self.assertTrue(tv.on())
        self.assertEqual(self.file.read_text().strip(), "192.0.2.9")


if __name__ == "__main__":
    unittest.main()
