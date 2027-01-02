#!/usr/bin/env python3
"""The Kubb's own things (dock/local.py), with the real server: linked from the
TV, its players, games installed, played (a made-up Dolphin) and saved for the
family; its updates, on trial, and back when they fail. Run: python3 tools/ci/dock-local-test.py"""
import hashlib
import http.server
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer

WORK = pathlib.Path(tempfile.mkdtemp(prefix="maos-local-"))
os.environ.update(HOME=str(WORK), USERPROFILE=str(WORK))
for name in ("XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR"):
    os.environ.pop(name, None)
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "dock"))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shell = load("maos_dock", "dock/maos-dock.py")
m = load("maos_server", "server/maos-server.py")
import dolphin  # noqa: E402
import packages  # noqa: E402
import server  # noqa: E402
import updates  # noqa: E402
import wifi  # noqa: E402

m.DATA = str(WORK / "server")
m.PublicHandler.log_message = lambda *a: None
httpd = ThreadingHTTPServer(("127.0.0.1", 0), m.PublicHandler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:%d" % httpd.server_address[1]
FAKE = WORK / "dolphin"
FAKE.write_text("""#!/bin/sh
echo "$@" > "$HOME/dolphin-args"
while [ "$1" != -u ]; do shift; done
d="$2/GC/EUR/Card A"; mkdir -p "$d"
cat "$d"/*.gci > "$2/seen" 2>/dev/null
cp "$2/write" "$d/01-GAME.gci"
sleep 0.3
""")
FAKE.chmod(0o755)
dolphin.DOLPHIN = str(FAKE)


def package(name, files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)
    pathlib.Path(m.library_dir()).mkdir(parents=True, exist_ok=True)
    (pathlib.Path(m.library_dir()) / name).write_bytes(out.getvalue())


def until(fn, seconds=12):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = fn()
        if got:
            return got
        time.sleep(0.05)
    return fn()


class Case(unittest.TestCase):
    count = 0

    def setUp(self):
        Case.count += 1
        self.home = WORK / f"dock{Case.count}"
        shell.local.HOME = self.home
        self.dock = shell.Dock()
        self.events = []
        self.dock.to_pages = lambda name, args: self.events.append((name, [json.loads(a) if isinstance(a, str) else a for a in args]))

    def ask(self, method, *args):
        key = [""] if shell.BRIDGE["methods"][method]["key"] else []
        return self.dock.bridge(method, key + list(args))

    def json(self, method, *args):
        return json.loads(self.ask(method, *args))

    def told(self, name, field=None):
        return [a[0] if a else None for n, a in self.events if n == name and (field is None or field in a[0])]

    def link(self, name="tele"):
        self.assertTrue(self.ask("linkServer", URL))
        asked = until(lambda: self.told("maosServerEvent", "ask"))[-1]["ask"]
        lid = asked["url"].split("tv=")[1]
        self.assertEqual(m.link_asked(lid)["code"], asked["code"])
        m.accept_link(lid, f"{name}-{Case.count}")
        self.assertTrue(until(lambda: self.told("maosServerEvent", "paired")))

    def players(self):
        return json.loads(self.json("getStorage")["maos.profiles"])

    def page_starts(self):
        """What the interface says at its start."""
        self.ask("setServerProfiles", json.dumps(self.players()))

    def quiet(self):
        self.assertTrue(until(lambda: self.json("getServer").get("last") and not self.json("getServer")["busy"]))


class AddGameTest(unittest.TestCase):
    """tools/dock/add-game.py: discs sent from the computer (a made-up dolphin-tool)."""

    def add(self, files, *more):
        at = pathlib.Path(tempfile.mkdtemp(dir=WORK))
        (at / "server").symlink_to(ROOT / "server")
        for name, data in files.items():
            (at / name).write_bytes(data)
        tool = at / "tool"
        tool.write_text("""#!/bin/sh
if [ "$1" = verify ]; then grep -q BROKEN "$5" && echo "Problems Found: Yes" || echo "Problems Found: No"; exit; fi
{ printf 'RVZ\\001'; head -c 84 /dev/zero; cat "$5"; } > "$7"
""")
        tool.chmod(0o755)
        env = dict(os.environ, MAOS_DOCK=str(ROOT / "dock"), DOLPHIN_TOOL=str(tool),
                   MAOS_DATABASE="http://127.0.0.1:9", MAOS_THUMBNAILS="http://127.0.0.1:9")
        return subprocess.run([sys.executable, str(ROOT / "tools/dock/add-game.py"), *files, *more],
                              cwd=at, env=env, capture_output=True, text=True)

    def disc(self, n, game=b"GEMP01", rest=b""):
        return game + bytes([n]) + b"\0" * 21 + b"\xc2\x33\x9f\x3d" + b"\0" * 300 + rest

    def test_a_game_of_two_discs_given_in_any_order(self):
        home = WORK / ".local/share/maos-console"
        got = self.add({"1-b.iso": self.disc(1), "2-a.iso": self.disc(0)}, "--id", "matrix", "--name", "L'Entrée")
        self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
        self.assertEqual([(g["file"], g["info"]["name"]) for g in packages.games(home)], [("matrix.rvz", "L'Entrée")])
        self.assertEqual((home / "roms/matrix.rvz").read_bytes()[0x58 + 6], 0)
        self.assertEqual([f.read_bytes()[0x58 + 6] for f in packages.discs(home, "matrix.rvz")], [1])
        for files, why in (({"1-a.iso": self.disc(0), "2-b.iso": self.disc(1, b"GALP01")}, "not the discs of one game"),
                           ({"1-b.iso": self.disc(1)}, "not the discs of one game"),
                           ({"1-c.iso": self.disc(0, rest=b"BROKEN")}, "damaged"),
                           ({"1-d.nes": b"x"}, "not a disc")):
            got = self.add(files, "--id", "other")
            self.assertNotEqual(got.returncode, 0)
            self.assertIn(why, got.stderr)
        self.assertEqual(len(packages.games(home)), 1)
        # Its right stick, later and without its discs: the rest of its info stays.
        before = packages.info(home, "matrix.rvz")
        for invert, want in (("x", {"invert": "x"}), ("xy", {"invert": "xy"}), ("none", {})):
            got = self.add({}, "--id", "matrix", "--invert", invert)
            self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
            self.assertEqual(packages.info(home, "matrix.rvz"), dict(before, **want))
        for more, want in ((("--wide", "yes"), {"wide": True}), (("--invert", "y"), {"wide": True, "invert": "y"}),
                           (("--wide", "no"), {"invert": "y"}), (("--wide", "no", "--invert", "none"), {})):
            got = self.add({}, "--id", "matrix", *more)
            self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
            self.assertEqual(packages.info(home, "matrix.rvz"), dict(before, **want))
        for more, why in ((("--id", "tak", "--invert", "x"), "there: matrix"), (("--id", "matrix"), "without a file")):
            got = self.add({}, *more)
            self.assertNotEqual(got.returncode, 0)
            self.assertIn(why, got.stderr)


class WifiTest(unittest.TestCase):
    """dock/wifi.py with a made-up nmcli: the networks kept, one that is on, their passwords."""

    def setUp(self):
        self.kept = {"u1": ["Maison", "right-one", "home"]}               # id: network, password, name
        self.on, self.near, self.told = None, {"Maison", "Voisin"}, []
        self.cable = False
        self.right = {"Maison": "right-one", "Voisin": "theirs-12"}
        old = wifi.run
        self.addCleanup(lambda: setattr(wifi, "run", old))
        wifi.run = self.nmcli
        self.wifi = wifi.Wifi(lambda name, e: self.told.append(e))

    def nmcli(self, *a, timeout=10):
        a = [x for i, x in enumerate(a) if x != "--wait" and (not i or a[i - 1] != "--wait")]
        if "TYPE,STATE" in a:
            return True, "wifi:disconnected\n" + "ethernet:connected\n" * self.cable, ""
        if "device" in a and "DEVICE,TYPE" in a:
            return True, "wlan0:wifi\n", ""
        if "list" in a:
            return True, "".join(f"{'*' if self.on == n else ' '}:{n}:80:WPA2\n" for n in sorted(self.near)), ""
        if a[:3] == ["-t", "-f", "UUID,TYPE"]:
            return True, "".join(f"{u}:802-11-wireless\n" for u in self.kept), ""
        if a[0] == "-g":
            return True, self.kept[a[-1]][0] + "\n", ""
        self.assertEqual(a[0], "connection", a)
        if a[1] == "add":
            self.kept["new"] = [a[a.index("ssid") + 1], a[a.index("wifi-sec.psk") + 1], a[a.index("con-name") + 1]]
            return True, "", ""
        id_ = next((u for u, k in self.kept.items() if u == a[3] or (a[2] == "id" and k[2] == a[3])), None)
        if id_ is None:
            return False, "", "Error: unknown connection"
        if a[1] == "delete":
            self.on = None if self.on == self.kept[id_][0] and id_ == "new" else self.on
            del self.kept[id_]
        elif a[1] == "modify" and a[4] == "connection.id":
            self.kept[id_][2] = a[5]
        elif a[1] == "up":
            name, password, _ = self.kept[id_]
            self.on = None
            if name not in self.near:
                return False, "", "Error: Connection activation failed: The Wi-Fi network could not be found"
            if password != self.right[name]:
                return False, "", "Error: Connection activation failed: Secrets were required, but not provided."
            self.on = name
        return True, "", ""

    def join(self, *a):
        self.assertTrue(self.wifi.connect(*a))
        self.assertTrue(until(lambda: not self.wifi.joining and len(self.told) > 1))
        said, self.told[:] = self.told[-1], []
        return said.get("error"), self.on

    def test_a_cable_is_the_network_too(self):
        self.assertEqual((self.wifi.status().get("wired"), self.wifi.level()), (False, 0))
        self.cable = True
        self.assertEqual((self.wifi.status()["wired"], self.wifi.level()), (True, 3))
        self.on = "Maison"                                                # seen at the next question, no event
        self.assertTrue(self.wifi.status()["connected"])

    def test_a_network_kept_needs_no_password(self):
        self.assertEqual({n["ssid"]: n["known"] for n in self.wifi.networks()["networks"]}, {"Maison": True, "Voisin": False})
        self.assertEqual(self.join("Maison", ""), (None, "Maison"))

    def test_a_wrong_password_never_replaces_the_right_one(self):
        self.assertEqual(self.join("Maison", "wrong-one"), ("wrong-password", "Maison"))      # back on it
        self.assertEqual(self.kept, {"u1": ["Maison", "right-one", "home"]})
        self.assertEqual(self.join("Voisin", "wrong-one"), ("wrong-password", None))
        self.assertEqual(list(self.kept), ["u1"])

    def test_a_right_password_is_kept_in_place_of_the_old_one(self):
        self.right["Maison"] = "changed-1"
        self.assertEqual(self.join("Maison", ""), ("wrong-password", None))
        self.assertEqual(self.join("Maison", "changed-1"), (None, "Maison"))
        self.assertEqual(self.kept, {"new": ["Maison", "changed-1", "Maison"]})

    def test_out_of_reach_is_not_a_wrong_password(self):
        self.near.discard("Maison")
        self.assertEqual(self.join("Maison", "right-one"), ("timeout", None))


class AloneTest(Case):
    def test_every_method_is_answered(self):
        here = {n[3:] for n in dir(shell.local.Local) if n.startswith("do_")} | {n[7:] for n in dir(shell.Dock) if n.startswith("screen_")}
        self.assertEqual(here, {n for n, i in shell.BRIDGE["methods"].items() if i["kind"] != "hand"})

    def test_a_new_console_has_a_player_and_the_admin(self):
        self.assertEqual([p["name"] for p in self.players()], ["Joueur 1", "Admin"])
        self.assertEqual(self.json("getServer"), {"linked": False})
        self.assertFalse(self.ask("serverLibrary"))

    def test_storage_survives_a_restart_and_a_damaged_file(self):
        self.ask("setStorage", "maos.p.x.sound", "false")
        self.ask("setStorage", "maos.serverAddress", '"a"')
        again = shell.Dock()
        self.assertEqual(again.local.storage["maos.serverAddress"], '"a"')
        (self.home / "storage.json").write_text("{", encoding="utf-8")
        self.assertEqual(shell.Dock().local.storage["maos.p.x.sound"], "false")

    def test_files_stay_in_their_folders(self):
        (self.home / "art").mkdir()
        (self.home / "art/a.png").write_bytes(b"x")
        self.assertEqual(self.dock.local.file("art/a.png"), ("image/png", b"x"))
        (self.home / "server.json").write_text("{}")
        for path in ("server.json", "art/../server.json", "/etc/passwd", "art/../../x", "saves/a", "art", ""):
            self.assertIsNone(self.dock.local.file(path), path)
        self.assertIsNone(self.dock.local.app_file("x", "../app.json"))
        self.assertIsNone(self.dock.local.app_file("..", "server.json"))

    def test_addresses(self):
        self.assertEqual(server.address(" jeux.example.fr/ "), "https://jeux.example.fr")
        self.assertEqual(server.address("https://jeux.example.fr:8443/x"), "https://jeux.example.fr:8443")
        self.assertIsNone(server.address("http://jeux.example.fr"))

    def test_a_bad_package_leaves_nothing(self):
        roms = self.home / "roms"
        roms.mkdir()
        for i, files in enumerate(({"game.json": "{}"}, {"game.json": json.dumps({"id": "../x", "rom": "x.nes"}), "x.nes": b"x"},
                                   {"game.json": json.dumps({"id": "x", "rom": "x.exe"}), "x.exe": b"x"})):
            f = roms / f"bad{i}.mgame"
            with zipfile.ZipFile(f, "w") as z:
                for n, data in files.items():
                    z.writestr(n, data)
            with self.assertRaises(server.Told):
                self.dock.local.installed(f)
        self.assertEqual(list(roms.iterdir()), [])
        self.assertEqual(self.json("listGames"), [])


class FamilyTest(Case):
    @classmethod
    def setUpClass(cls):
        m.new_admin_link(URL)                                  # maOS Admin is on, its address known
        cls.lola, cls.tom = (m.add_member(n, c)["id"] for n, c in (("Lola", "pink"), ("Tom", "green")))
        package("kart.mgame", {"game.json": json.dumps({"format": 1, "id": "kart", "name": "Kart", "platform": "gc", "rom": "kart.rvz"}),
                               "kart.rvz": b"disc" * 500, "cover.png": b"\x89PNGkart"})
        package("horloge.mapp", {"app.json": json.dumps({"format": 1, "id": "horloge", "name": "Horloge", "start": "index.html"}),
                                 "web/index.html": "<h1>12:00</h1>", "web/../../evil": "x"})

    def test_from_a_new_tv_to_the_familys_save(self):
        self.page_starts()
        self.link()
        self.assertTrue(until(lambda: len(self.players()) == 3))
        self.assertEqual([(p["name"], p.get("member")) for p in self.players()], [("Lola", self.lola), ("Tom", self.tom), ("Admin", None)])
        self.page_starts()
        self.quiet()
        self.assertEqual({x["name"] for x in self.json("getFamily")["members"]}, {"Lola", "Tom"})
        self.assertNotIn(json.loads((self.home / "server.json").read_text())["key"], json.dumps(self.events) + self.ask("getServer"))
        if os.name != "nt":
            self.assertEqual((self.home / "server.json").stat().st_mode & 0o777, 0o600)
        # The library, then a game and an app.
        self.assertTrue(self.ask("serverLibrary"))
        library = until(lambda: self.told("maosLibraryEvent"))[0]
        items = library["items"]
        self.assertTrue(0 < library["space"]["games"] < library["space"]["total"])
        self.assertEqual(self.json("getSpace")["games"], 0)
        self.assertEqual({i["file"] for i in items}, {"kart.mgame", "horloge.mapp"})
        for i in items:
            self.assertTrue(self.ask("installFromServer", i["id"], i["file"]))
        until(lambda: len(self.told("maosDownloadEvent", "state")) and
              len([e for e in self.told("maosDownloadEvent") if e["state"] == "done"]) == 2)
        game = self.json("listGames")[0]
        space = self.json("getSpace")
        self.assertEqual(space["games"], game["size"])
        self.assertTrue(0 < space["free"] <= space["total"])
        self.assertEqual((game["file"], game["info"]["name"], game["images"]), ("kart.rvz", "Kart", ["cover"]))
        self.assertEqual(self.dock.local.file("art/kart.png")[1], b"\x89PNGkart")
        self.assertEqual(self.json("listApps")[0]["name"], "Horloge")
        self.assertEqual(self.dock.local.app_file("horloge", "index.html"), ("text/html", b"<h1>12:00</h1>"))
        self.assertFalse(any(f.name == "evil" for f in WORK.rglob("evil")))
        self.assertEqual([f.name for f in (self.home / "roms").iterdir()], ["kart.rvz"])
        # Played: its save is Lola's, on the server too.
        lola = self.players()[0]["id"]
        dolphin.USER.mkdir(parents=True, exist_ok=True)
        (dolphin.USER / "write").write_bytes(b"first")
        self.play(lola)
        self.assertEqual([s["path"] for s in self.json("listSaves", lola)], ["kart.srm"])
        save = until(lambda: m.family_saves(self.lola))[0]
        self.assertEqual((save["system"], save["file"]), ("gc", "kart.srm"))
        # Another console plays: the next start here has its save.
        there = m.add_console("portable")
        call = self.other(there)
        head = call("GET", "/v1/family/saves")["saves"][0]["head"]
        card = dolphin.pack({"EUR/01-GAME.gci": b"on the portable"})
        call("PUT", f"/v1/family/saves/{self.lola}/gc/kart.srm", card, {"X-Version": head["id"], "X-Mtime": "5000"})
        (dolphin.USER / "write").write_bytes(b"third")
        self.play(lola)
        self.assertEqual((dolphin.USER / "seen").read_bytes(), b"on the portable")
        self.quiet()
        # Both moved on: asked, not started; chosen, it starts.
        head = until(lambda: (lambda h: h["console"] != "portable" and h)(call("GET", "/v1/family/saves")["saves"][0]["head"]))
        call("PUT", f"/v1/family/saves/{self.lola}/gc/kart.srm", dolphin.pack({"EUR/01-GAME.gci": b"theirs"}),
             {"X-Version": head["id"], "X-Mtime": "6000"})
        (self.home / "saves" / lola / "kart.srm").write_bytes(dolphin.pack({"EUR/01-GAME.gci": b"ours"}))
        self.events.clear()
        self.assertEqual(self.ask("playGame", "dolphin", "kart.rvz", lola, "Kart"), "ok")
        choice = until(lambda: self.told("maosSaveChoice"))[0]
        self.assertEqual([v["here"] for v in choice["versions"]], [False, True])
        self.assertEqual(self.told("maosDockGame"), [])
        self.ask("chooseSave", lola, "kart.rvz", choice["versions"][1]["id"], choice["from"])
        self.assertTrue(until(lambda: self.told("maosSaveChoice", "chosen")))
        self.play(lola)
        self.assertEqual((dolphin.USER / "seen").read_bytes(), b"ours")
        # No server: it plays all the same, and the save goes later.
        self.quiet()
        url, self.dock.local.server.cfg["url"] = self.dock.local.server.cfg["url"], "http://127.0.0.1:9"
        (dolphin.USER / "write").write_bytes(b"offline")
        self.play(lola)
        self.assertTrue(until(lambda: self.json("getServer")["error"] == "network"))
        self.assertTrue(until(lambda: self.told("maosServerEvent", "waiting")))          # said: not there yet
        self.dock.local.server.cfg["url"] = url
        self.events.clear()
        self.ask("backupNow")
        self.assertTrue(until(lambda: self.told("maosServerEvent", "sent")))             # said: there
        self.events.clear()
        self.quiet()
        self.ask("backupNow")
        self.assertTrue(until(lambda: len(self.told("maosServerEvent")) > 1))
        self.assertEqual(self.told("maosServerEvent", "sent"), [])                       # nothing new: not a word
        self.assertTrue(until(lambda: hashlib.sha256((self.home / "saves" / lola / "kart.srm").read_bytes()).hexdigest()
                              == m.family_saves(self.lola)[0]["head"]["sha"]))
        # A second disc: said to Dolphin after the first, never a game of its own.
        disc = WORK / "second"
        disc.write_bytes(b"disc 2")
        packages.keep_discs(self.home, "kart.rvz", [disc])
        self.assertEqual([g["file"] for g in self.json("listGames")], ["kart.rvz"])
        self.assertEqual(self.json("getSpace")["games"], game["size"] + 6)
        self.play(lola)
        said = (WORK / "dolphin-args").read_text().split()
        self.assertEqual([pathlib.Path(b).name for a, b in zip(said, said[1:], strict=False) if a == "-e"], ["kart.rvz", "kart.2.rvz"])
        # Removed: the saves stay.
        self.assertTrue(self.ask("deleteGame", "kart.rvz"))
        self.assertTrue(self.ask("deleteApp", "horloge"))
        self.assertEqual((self.json("listGames"), self.json("listApps")), ([], []))
        self.assertEqual(list((self.home / "discs").iterdir()), [])
        self.assertEqual(len(self.json("listSaves", lola)), 1)

    def play(self, profile):
        self.assertEqual(self.ask("playGame", "dolphin", "kart.rvz", profile, "Kart"), "ok")
        self.assertTrue(until(lambda: self.dock.game.done and self.dock.local.server.family.playing is None))
        self.assertEqual(self.dock.game.state, "ended")

    def other(self, key):
        def call(method, path, body=None, headers=None):
            req = urllib.request.Request(URL + path, data=body, method=method, headers=dict(headers or {}, Authorization="Bearer " + key))
            with urllib.request.urlopen(req) as r:
                return json.loads(r.read())
        return call

    def test_a_console_with_players_keeps_them(self):
        self.ask("setStorage", "maos.profiles", json.dumps([{"id": "p1", "name": "Zoé", "color": "red"}, {"id": "admin", "name": "Admin", "admin": True}]))
        self.link()
        time.sleep(3.5)
        self.assertEqual([p["name"] for p in self.players()], ["Zoé", "Admin"])

    def test_a_game_cut_short_is_found_again(self):
        self.dock.local.storage["maos.profiles"] = json.dumps([{"id": "p1", "name": "Zoé"}, {"id": "admin", "admin": True}])
        dolphin.saves.write(dolphin.USER / "GC/EUR/Card A/01-GAME.gci", b"cut short")
        dolphin.saves.write(dolphin.OUT, json.dumps({"rom": "kart.rvz", "profile": "p1", "look": ""}).encode())
        dolphin.recover(self.dock.local)
        self.assertEqual(dolphin.unpack((self.home / "saves/p1/kart.srm").read_bytes()), {"EUR/01-GAME.gci": b"cut short"})


class UpdatesTest(Case):
    def setUp(self):
        super().setUp()
        self.up = self.dock.updates
        self.place = WORK / f"box{Case.count}/maos/dock"
        self.place.mkdir(parents=True)
        (self.place / "maos-dock.py").write_text('\nVERSION = "0.0.1"\n')
        self.was, updates.HERE = updates.HERE, self.place
        self.assets, self.restarted = {}, []
        self.up.restart = lambda: self.restarted.append(1)
        self.up.version = "0.0.1"
        self.up.releases = lambda: [{"tag_name": t, "assets": [{"name": n, "digest": "sha256:" + hashlib.sha256(d).hexdigest(),
                                                                "browser_download_url": n}]} for t, (n, d) in self.assets.items()]
        self.ask_was, server.ask = server.ask, lambda url, **k: io.BytesIO(next(d for n, d in self.assets.values() if n == url))

    def tearDown(self):
        updates.HERE, server.ask = self.was, self.ask_was

    def zip(self, files):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for n, data in files.items():
                z.writestr(n, data)
        return out.getvalue()

    def ui(self, v):
        self.assets["v" + v] = (f"maos-ui-{v}.zip", self.zip({"index.html": "<head>" + v, "version.json": json.dumps({"version": v})}))

    def shell(self, v, text=None):
        self.assets["dock-v" + v] = (f"maos-dock-{v}.zip", self.zip({"maos-dock.py": text or f'\nVERSION = "{v}"\n'}))

    def keep(self):
        subprocess.run(["sh", str(ROOT / "tools/dock/keep.sh")], check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, HOME=str(self.place.parent.parent)))

    def test_interface_kept_when_it_starts(self):
        self.ui("99.0.0")
        self.up._check()
        self.assertEqual((self.up.status["state"], self.up.ui_version()), ("ready", "99.0.0"))
        self.up.shown()
        self.ask("ready")
        self.assertIsNone(self.up.timer)
        self.up.back()
        self.assertEqual(self.up.ui_version(), "99.0.0")

    def test_interface_back_when_it_does_not(self):
        self.ui("99.0.0")
        self.up._check()
        self.up.shown()
        self.ask("ready")
        self.ui("99.0.1")
        self.up._check()
        was, updates.TRIAL_S = updates.TRIAL_S, 0.2
        self.up.shown()
        self.assertTrue(until(lambda: self.up.ui_version() == "99.0.0"))
        updates.TRIAL_S = was
        self.up._check()
        self.assertEqual(self.up.ui_version(), "99.0.0")       # not taken again
        self.ui("99.0.2")
        self.up._check()
        self.assertEqual(self.up.ui_version(), "99.0.2")

    def test_damaged_or_wrong_ones_are_refused(self):
        self.ui("99.0.0")
        good = self.up.releases()
        good[0]["assets"][0]["digest"] = "sha256:00"
        self.up.releases = lambda: good
        self.up._check()
        self.assertEqual(self.up.status["state"], "error")
        self.assertFalse(self.up.ui.exists())
        (self.place.parent / "keep-shell").touch()
        for text in ('\nVERSION = "1.0.0"\ndef x(:\n', '\nVERSION = "3.0.0"\n'):
            self.assets.clear()
            self.shell("1.0.0", text)
            self.up.releases = lambda: [{"tag_name": t, "assets": [{"name": n, "digest": "sha256:" + hashlib.sha256(d).hexdigest(),
                                                                    "browser_download_url": n}]} for t, (n, d) in self.assets.items()]
            self.up._check()
            self.assertEqual(self.up.status["state"], "error")
            self.assertEqual(self.restarted, [])
            self.assertIn("0.0.1", (self.place / "maos-dock.py").read_text())

    @unittest.skipIf(os.name == "nt", "sh")
    def test_shell_kept_or_back(self):
        self.keep()                                            # the service starts
        self.shell("1.0.0")
        self.up._check()
        self.assertEqual(self.restarted, [1])
        self.keep()
        self.up.started()
        for _ in range(4):
            self.keep()
        self.assertIn("1.0.0", (self.place / "maos-dock.py").read_text())
        self.up.version = "1.0.0"
        self.shell("1.0.1")
        self.up._check()
        for _ in range(2):                                     # it dies twice before it answers
            self.keep()
            self.assertIn("1.0.1", (self.place / "maos-dock.py").read_text())
        self.keep()
        self.assertIn("1.0.0", (self.place / "maos-dock.py").read_text())
        self.up._check()
        self.assertEqual(self.restarted, [1, 1])               # not taken again

    @unittest.skipIf(os.name == "nt", "sh")
    def test_cut_during_the_swap(self):
        os.replace(self.place, self.place.parent / "dock-before")
        self.keep()
        self.assertTrue((self.place / "maos-dock.py").is_file())

    def test_a_connection_cut_is_only_a_time_without_network(self):
        cut = http.server.BaseHTTPRequestHandler

        class Cut(cut):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "1000")
                self.end_headers()
                self.wfile.write(b"only this")

            def log_message(self, *a):
                pass
        web = ThreadingHTTPServer(("127.0.0.1", 0), Cut)
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        with self.ask_was("http://127.0.0.1:%d/" % web.server_address[1]) as r, self.assertRaises(OSError):
            r.read()

    def test_the_updates_go_on_whatever_happens(self):
        was = updates.LOOK_S, updates.EVERY_S
        updates.LOOK_S, updates.EVERY_S = 0.02, 0.05
        tries = []

        def bad():
            tries.append(1)
            if len(tries) < 3:
                raise RuntimeError("never seen before")
        self.up._check = bad
        self.up.start()
        self.assertTrue(until(lambda: len(tries) > 3, 3))
        updates.LOOK_S, updates.EVERY_S = was[0], 1e9

    def test_shell_waits_for_the_game(self):
        (self.place.parent / "keep-shell").touch()
        self.shell("1.0.0")
        self.dock.app_open = True
        self.up.check()
        self.assertTrue(until(lambda: self.up.status["state"] == "waiting"))
        self.assertEqual(self.restarted, [])
        self.dock.app_open = False
        self.assertTrue(until(lambda: self.restarted, 8))


class PackagesTest(unittest.TestCase):
    def test_paths(self):
        for p in ("a/b.js", "index.html"):
            self.assertTrue(packages.app_path(p))
        for p in ("", "../a", "a/../b", ".x", "a//b", "a\\b", "c:x", "/a", None):
            self.assertFalse(packages.app_path(p), p)


if __name__ == "__main__":
    unittest.main()
