"""Tests of maos-server.py: the consoles' API, the owner API, the web page,
the library, the checks and the alerts. Python's standard library only, like
the server; nothing reaches the internet.

    python3 -m unittest discover -s server/tests -v
"""

import datetime
import glob
import http.server
import importlib.util
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(os.path.dirname(HERE), "maos-server.py")
sys.path.insert(0, HERE)
from fake_google import CLIENT, SECRET, FakeGoogle      # noqa: E402

# Never the internet: the libretro database and thumbnails point nowhere.
os.environ["MAOS_DATABASE"] = "file:///nonexistent/metadat"
os.environ["MAOS_THUMBNAILS"] = "file:///nonexistent/thumbnails"

spec = importlib.util.spec_from_file_location("maos_server", SERVER)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(method, url, body=None, headers=None):
    """(status, headers, body bytes) of an HTTP call, errors included."""
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with NO_PROXY.open(req, timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def package(pid="tetris", name="Tetris", kind="game", rom="t.gb", extra=None, cover=False):
    def put(z, file, data):
        z.writestr(zipfile.ZipInfo(file), data)      # its own fixed date: the same package, the same bytes

    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        info = {"id": pid, "name": name}
        if kind == "game":
            info.update({"rom": rom, "platform": "gb", "year": "1989"})
            put(z, rom, b"x" * 64)
        else:
            info["url"] = "https://example.org/"
        info.update(extra or {})
        put(z, "game.json" if kind == "game" else "app.json", json.dumps(info))
        if cover:
            put(z, "cover.png", m.maos_icon(8, False))
    return b.getvalue()


class Receiver:
    """A stand-in for a Discord webhook: keeps every POST it gets."""

    def __init__(self):
        got = self.got = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8")
                got.append({"title": self.headers["Title"], "priority": self.headers["Priority"],
                            "click": self.headers.get("Click"), "body": body,
                            "type": self.headers.get("Content-Type"), "agent": self.headers.get("User-Agent")})
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d/topic" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class ServerCase(unittest.TestCase):
    """A server of its own on free ports, with empty data, for each test."""

    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="maos-test-")
        os.chmod(self.data, 0o700)
        m.DATA = self.data
        for cache in (m.library_cache, m.web_failures, m.seen_written, m.session_written):
            cache.clear()
        m.latest_cache.clear()
        m.latest_cache.update(at=time.time() + 3600, version=None)       # never GitHub from the tests
        m.UPDATE_UNIT = os.path.join(self.data, "no-such-unit")
        m.Handler.log_message = lambda *a: None
        self.public = ThreadingHTTPServer(("127.0.0.1", 0), m.PublicHandler)
        self.admin = ThreadingHTTPServer(("127.0.0.1", 0), m.AdminHandler)
        for s in (self.public, self.admin):
            threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.pub = "http://127.0.0.1:%d" % self.public.server_address[1]
        self.adm = "http://127.0.0.1:%d" % self.admin.server_address[1]
        os.environ["MAOS_PORT"] = str(self.public.server_address[1])
        os.environ["MAOS_ADMIN_PORT"] = str(self.admin.server_address[1])

    def tearDown(self):
        for s in (self.public, self.admin):
            s.shutdown()
            s.server_close()
        shutil.rmtree(self.data, ignore_errors=True)

    # Helpers
    def console(self, name="salon"):
        return m.add_console(name)

    def v1(self, method, path, key, body=None, headers=None):
        h = {"Authorization": "Bearer " + key}
        h.update(headers or {})
        return call(method, self.pub + "/v1/" + path, body, h)

    def put_save(self, key, path, data, mtime=1764590000000):
        return self.v1("PUT", "saves/" + path, key, data, {"X-Mtime": str(mtime)})

    def owner(self, method, path, body=None, change=True):
        h = {"X-Maos-Admin": "1"} if change else {}
        return call(method, self.adm + "/api/" + path, body, h)

    def sign_in(self, device="test"):
        link = m.new_admin_link(self.pub)
        token = link.split("login=", 1)[1]
        status, headers, _ = call("POST", self.pub + "/admin/api/login", {"token": token, "device": device})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        return {"Cookie": cookie}

    def web(self, method, path, body=None, cookie=None, change=True):
        h = dict(cookie or {})
        if change:
            h["X-Maos-Admin"] = "1"
        return call(method, self.pub + "/admin/api/" + path, body, h)


# ----------------------------------------------------------------- Family ----

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


class FamilyTest(ServerCase):
    def member(self, name="Mattis", color="blue"):
        status, _, body = self.owner("POST", "members", {"name": name, "color": color})
        self.assertEqual(status, 200, body)
        return json.loads(body)

    def test_members_made_changed_removed(self):
        a = self.member()
        self.assertRegex(a["id"], r"^m-[0-9a-f]{6}$")
        self.assertEqual(self.owner("POST", "members", {"name": "mattis", "color": "red"})[0], 400)   # same name
        self.assertEqual(self.owner("POST", "members", {"name": "Léa", "color": "gold"})[0], 400)      # not a colour
        self.assertEqual(self.owner("POST", "members", {"name": "", "color": "red"})[0], 400)
        self.assertEqual(self.owner("POST", "members", {"name": "Léa"}, change=False)[0], 403)
        status, _, body = self.owner("POST", "members/" + a["id"], {"name": "  Mattis   C. ", "color": "teal"})
        self.assertEqual((status, json.loads(body)["name"], json.loads(body)["color"]), (200, "Mattis C.", "teal"))
        self.assertEqual(self.owner("POST", "members/m-nobody", {"name": "X"})[0], 404)
        fam = json.loads(self.owner("GET", "members", change=False)[2])
        self.assertEqual([x["name"] for x in fam["members"]], ["Mattis C."])
        self.assertEqual(os.stat(os.path.join(self.data, "members.json")).st_mode & 0o777, 0o600)
        self.assertEqual(self.owner("DELETE", "members/" + a["id"])[0], 200)
        self.assertEqual(self.owner("DELETE", "members/" + a["id"])[0], 404)

    def test_photos(self):
        a = self.member()
        self.assertEqual(self.owner("PUT", "avatars/" + a["id"], b"<svg/>")[0], 400)     # not a picture
        self.assertEqual(self.owner("PUT", "avatars/" + a["id"], PNG)[0], 200)
        self.assertEqual(self.owner("PUT", "avatars/" + a["id"], JPEG)[0], 200)        # replaces it
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, "avatars"))), [a["id"] + ".jpg"])
        self.assertEqual(self.owner("PUT", "avatars/hero", PNG)[0], 404)                # a member's only
        self.assertEqual(self.owner("PUT", "avatars/../x", PNG)[0], 404)
        status, headers, body = self.owner("GET", "avatars/" + a["id"], change=False)
        self.assertEqual((status, headers["Content-Type"], body), (200, "image/jpeg", JPEG))
        fam = json.loads(self.owner("GET", "members", change=False)[2])
        self.assertEqual((fam["members"][0]["avatar"], [x["id"] for x in fam["avatars"]]), (a["id"], [a["id"]]))
        self.assertEqual(self.owner("DELETE", "avatars/" + a["id"])[0], 200)
        self.assertEqual(self.owner("DELETE", "avatars/" + a["id"])[0], 404)
        fam = json.loads(self.owner("GET", "members", change=False)[2])
        self.assertEqual((fam["members"][0]["avatar"], fam["avatars"]), (None, []))
        self.owner("PUT", "avatars/" + a["id"], PNG)
        self.owner("DELETE", "members/" + a["id"])                                      # their photo goes with them
        self.assertEqual(os.listdir(os.path.join(self.data, "avatars")), [])

    def test_console_sees_the_family_with_its_key(self):
        key = self.console()
        a, b = self.member(), self.member("Léa", "pink")
        self.owner("PUT", "avatars/" + a["id"], PNG)
        self.assertEqual(self.v1("GET", "members", "wrong")[0], 401)
        self.assertEqual(call("GET", self.pub + "/v1/avatars/" + a["id"])[0], 401)
        fam = json.loads(self.v1("GET", "members", key)[2])
        self.assertEqual([(x["name"], x["avatar"]) for x in fam["members"]], [("Mattis", a["id"]), ("Léa", None)])
        self.assertEqual([x["id"] for x in fam["avatars"]], [a["id"]])
        self.assertNotIn("profiles", fam)
        self.assertEqual(self.v1("GET", "avatars/" + a["id"], key)[2], PNG)
        self.assertEqual(self.v1("GET", "avatars/" + b["id"], key)[0], 404)

    def test_consoles_not_updated_yet(self):
        """Dock 0.7.13, shell 0.4.100 and older: what they still ask is refused, never broken."""
        key = self.console()
        a = self.member()
        self.assertEqual(json.loads(self.v1("GET", "members", key)[2])["unlocks"], [])
        for path, body in (("redeem", {"code": "7KQ2-X9PF-3M8T"}), ("unlocks", {"member": a["id"]}),
                           ("members/%s/avatar" % a["id"], {"avatar": "hero"}), ("nothing", {})):
            self.assertEqual(self.v1("POST", path, key, body)[0], 404, path)

    def test_an_older_server_data(self):
        """Packs and avatars to unlock (version 36): nothing the family had is lost."""
        ids = [self.member(n)["id"] for n in ("Mattis", "Léa", "Tom", "Zoé")]
        def write(path, data):
            m.write_atomic(os.path.join(self.data, path), data)
        write("packs/noel/pack.json", b"{}")
        write("packs/noel/tetris.mgame", package())
        write("packs/noel/zelda.mgame", b"the pack's")
        write("library/zelda.mgame", b"the library's")
        for f, data in ((ids[0] + ".png", PNG + b"0"), (ids[1] + ".png", PNG + b"1"), (ids[2] + ".jpg", JPEG), ("hero.jpg", JPEG + b"h")):
            write("avatars/" + f, data)
        write("unlocks.json", b'{"unlocks": []}')
        with open(m.members_file(), encoding="utf-8") as f:
            members = json.load(f)["members"]
        for x, worn in zip(members, (ids[0], "hero", None, None), strict=True):         # own photo, a vault avatar, photo not worn, none
            x["avatar"] = worn
        m.write_private(m.members_file(), {"members": members})
        for _ in range(2):                                                              # started again: nothing more to do
            m.leave_packs_and_unlocks()
            lib = os.path.join(self.data, "library")
            self.assertEqual(sorted(os.listdir(lib)), ["tetris.mgame", "zelda.mgame"])
            with open(os.path.join(lib, "zelda.mgame"), "rb") as f:
                self.assertEqual(f.read(), b"the library's")
            self.assertEqual(sorted(os.listdir(os.path.join(self.data, "avatars"))), sorted([ids[0] + ".png", ids[1] + ".jpg"]))
            with open(os.path.join(self.data, "avatars", ids[1] + ".jpg"), "rb") as f:
                self.assertEqual(f.read(), JPEG + b"h")
            [aside] = glob.glob(os.path.join(self.data, "avatars-removed", "*"))
            self.assertEqual(sorted(os.listdir(aside)), sorted([ids[1] + ".png", ids[2] + ".jpg", "hero.jpg", "unlocks.json"]))
            self.assertEqual(len(glob.glob(os.path.join(self.data, "packs-removed", "*", "noel", "zelda.mgame"))), 1)
            self.assertFalse(os.path.exists(os.path.join(self.data, "packs")))
            self.assertNotIn("avatar", json.dumps(m.read_members()))

    def test_linked_profiles_shown_to_the_owner(self):
        key = self.console()
        a = self.member()
        self.v1("PUT", "profiles", key, [{"id": "p1", "name": "Mattis", "color": "blue", "member": a["id"]},
                                         {"id": "p2", "name": "Invité", "color": "red"}])
        fam = json.loads(self.owner("GET", "members", change=False)[2])
        self.assertEqual(fam["profiles"], [{"console": "salon", "profile": "p1", "name": "Mattis", "member": a["id"]}])

    def test_web_page_reaches_the_family(self):
        c = self.sign_in()
        m.write_web(dict(m.read_web(), enabled=True))
        self.assertEqual(self.web("POST", "members", {"name": "Mattis", "color": "blue"}, cookie=c)[0], 200)
        self.assertEqual(self.web("POST", "members", {"name": "Léa", "color": "blue"})[0], 401)
        fam = json.loads(self.web("GET", "members", cookie=c, change=False)[2])
        self.assertEqual(len(fam["members"]), 1)
        self.assertEqual(self.web("PUT", "avatars/" + fam["members"][0]["id"], PNG, cookie=c)[0], 200)


# --------------------------------------------------------------- Consoles ----

class ConsolesTest(ServerCase):
    def test_key_opens_its_console_only(self):
        key = self.console("salon")
        status, _, body = self.v1("GET", "hello", key)
        self.assertEqual((status, json.loads(body)), (200, {"console": "salon"}))
        self.assertEqual(self.v1("GET", "hello", "wrong")[0], 401)
        self.assertEqual(call("GET", self.pub + "/v1/hello")[0], 401)

    def test_key_is_stored_hashed(self):
        key = self.console()
        with open(os.path.join(self.data, "consoles.json")) as f:
            text = f.read()
        self.assertNotIn(key, text)
        self.assertEqual(os.stat(os.path.join(self.data, "consoles.json")).st_mode & 0o777, 0o600)

    def test_names_and_duplicates(self):
        for bad in ("", "Salon", "a b", "../x", "-x", "x" * 40):
            with self.assertRaises(ValueError):
                m.add_console(bad)
        self.console("salon")
        with self.assertRaises(ValueError):
            m.add_console("salon")

    def test_removed_console_leaves_saves_kept_aside(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"save")
        m.remove_console("salon")
        self.assertEqual(self.v1("GET", "hello", key)[0], 401)
        self.assertEqual(m.consoles_summary(), [])                              # gone from the list
        self.assertFalse(os.path.exists(os.path.join(self.data, "consoles/salon")))
        kept = glob.glob(os.path.join(self.data, "consoles-removed/*/salon/saves/leo/zelda.srm"))
        self.assertEqual(len(kept), 1)
        with self.assertRaises(ValueError):
            m.remove_console("salon")

    def test_console_without_key_can_leave(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"save")
        m.write_consoles({})                                                    # its key lost, its saves left
        self.assertEqual([c["name"] for c in m.consoles_summary()], ["salon"])
        m.remove_console("salon")
        self.assertEqual(m.consoles_summary(), [])

    def test_seen_and_upload_times(self):
        key = self.console()
        self.v1("GET", "hello", key)
        seen = m.read_seen("salon")
        self.assertIn("seen", seen)
        self.assertNotIn("upload", seen)
        self.assertIsNotNone(m.iso_time(seen["seen"]))
        self.put_save(key, "leo/zelda.srm", b"save")
        self.assertIn("upload", m.read_seen("salon"))


# ------------------------------------------------------------------ Saves ----

class SavesTest(ServerCase):
    def test_put_list_get(self):
        key = self.console()
        self.assertEqual(self.put_save(key, "leo/zelda.srm", b"one", 1764590000000)[0], 200)
        _, _, body = self.v1("GET", "saves", key)
        files = json.loads(body)["files"]
        self.assertEqual(files, [{"path": "leo/zelda.srm", "size": 3, "mtime": 1764590000000}])
        self.assertEqual(self.v1("GET", "saves/leo/zelda.srm", key)[2], b"one")

    def test_replaced_copy_kept(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"one")
        self.put_save(key, "leo/zelda.srm", b"two")
        with open(os.path.join(self.data, "consoles/salon/previous/leo/zelda.srm"), "rb") as f:
            self.assertEqual(f.read(), b"one")

    def test_past_versions(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"one")
        self.put_save(key, "leo/zelda.srm", b"two")
        self.put_save(key, "leo/zelda.state", b"big")
        self.put_save(key, "leo/zelda.state", b"bigger")
        root = os.path.join(self.data, "consoles/salon/versions/leo")
        self.assertEqual(os.listdir(root), ["zelda.srm"])
        folder = os.path.join(root, "zelda.srm")
        with open(os.path.join(folder, os.listdir(folder)[0]), "rb") as f:
            self.assertEqual(f.read(), b"one")

    def test_versions_thinned(self):
        folder = os.path.join(self.data, "v")
        start = datetime.datetime(2026, 1, 1)
        for h in range(24 * 60):                        # one every half hour, two months... of 30 days
            now = start + datetime.timedelta(minutes=30 * h)
            m.keep_version(folder, b"x", now)
        left = sorted(os.listdir(folder))
        self.assertLess(len(left), 70)
        self.assertGreaterEqual(len({n[:8] for n in left}), 30)
        self.assertEqual(left[-1], now.strftime("%Y%m%d-%H%M%S"))

    def test_delete_keeps_aside_and_undelete(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"one")
        self.assertEqual(self.v1("DELETE", "saves/leo/zelda.srm", key)[0], 200)
        self.assertEqual(self.v1("GET", "saves/leo/zelda.srm", key)[0], 404)
        deleted = m.console_files("salon")["deleted"]
        self.assertEqual(len(deleted), 1)
        status, _, _ = self.owner("POST", "consoles/salon/undelete", {"path": deleted[0]["path"]})
        self.assertEqual(status, 200)
        self.assertEqual(self.v1("GET", "saves/leo/zelda.srm", key)[2], b"one")
        # Back already: a second undelete of the same name is refused.
        self.v1("DELETE", "saves/leo/zelda.srm", key)
        self.put_save(key, "leo/zelda.srm", b"new")
        deleted = m.console_files("salon")["deleted"]
        self.assertEqual(self.owner("POST", "consoles/salon/undelete", {"path": deleted[0]["path"]})[0], 409)

    def test_owner_deletes_a_save(self):
        key = self.console()
        path = "leo/zelda.srm"
        def gone():
            return [g["path"] for g in json.loads(self.v1("GET", "saves", key)[2])["gone"]]
        def delete():
            return self.owner("POST", "consoles/salon/delete-save", {"path": path})[0]
        self.assertEqual(delete(), 404)
        self.put_save(key, path, b"one")
        self.put_save(key, path + ".png", b"picture")
        self.assertEqual(delete(), 200)
        self.assertEqual(self.v1("GET", "saves/" + path, key)[0], 404)
        self.assertEqual(gone(), [path, path + ".png"])
        # An older console sends its same copy again: it does not come back.
        self.assertEqual(self.put_save(key, path, b"one")[0], 200)
        self.assertEqual(self.v1("GET", "saves/" + path, key)[0], 404)
        # Put back, with its picture: the console is no longer told to delete it.
        aside = [d["path"] for d in m.console_files("salon")["deleted"] if d["name"] == "zelda.srm"]
        self.assertEqual(self.owner("POST", "consoles/salon/undelete", {"path": aside[0]})[0], 200)
        self.assertEqual(self.v1("GET", "saves/" + path + ".png", key)[2], b"picture")
        self.assertEqual(gone(), [])
        # Deleted, then played since on the console: a new save, kept.
        self.assertEqual(delete(), 200)
        self.assertEqual(self.put_save(key, path, b"newer")[0], 200)
        self.assertEqual(self.v1("GET", "saves/" + path, key)[2], b"newer")
        self.assertNotIn(path, gone())
        for bad in ("../x/y.srm", "leo/../../consoles.json", "zelda.srm", ""):
            self.assertEqual(self.owner("POST", "consoles/salon/delete-save", {"path": bad})[0], 404, bad)

    def test_unsafe_paths_refused(self):
        key = self.console()
        for path in ("../x/y.srm", "leo/../../consoles.json", ".hidden/a.srm", "leo/.a", "a/b/c.srm", "leo/a%2Fb"):
            self.assertIn(self.put_save(key, path, b"x")[0], (400, 404), path)
        self.assertFalse(os.path.exists(os.path.join(self.data, "x")))

    def test_mtime_required_and_size_limited(self):
        key = self.console()
        self.assertEqual(self.v1("PUT", "saves/leo/a.srm", key, b"x")[0], 400)
        status, _, _ = self.v1("PUT", "saves/leo/a.srm", key, b"x",
                               {"X-Mtime": "1", "Content-Length": str(m.MAX_SAVE + 1)})
        self.assertEqual(status, 413)

    def test_profiles(self):
        key = self.console()
        self.assertEqual(self.v1("GET", "profiles", key)[2], b"[]")
        self.assertEqual(self.v1("PUT", "profiles", key, [{"id": "leo", "name": "Léo"}])[0], 200)
        self.assertEqual(json.loads(self.v1("GET", "profiles", key)[2])[0]["name"], "Léo")
        self.assertEqual(self.v1("PUT", "profiles", key, {"not": "a list"})[0], 400)
        self.v1("PUT", "profiles", key, [{"id": "x", "name": "Joueur 1"}])
        folder = os.path.join(self.data, "consoles/salon/versions/profiles.json")
        with open(os.path.join(folder, os.listdir(folder)[0]), encoding="utf-8") as f:
            self.assertEqual(json.load(f)[0]["name"], "Léo")

    def test_one_console_cannot_see_another(self):
        a, b = self.console("a"), self.console("b")
        self.put_save(a, "leo/zelda.srm", b"a's")
        self.assertEqual(json.loads(self.v1("GET", "saves", b)[2])["files"], [])
        self.assertEqual(self.v1("GET", "saves/leo/zelda.srm", b)[0], 404)


# ----------------------------------------------------------- Family saves ----

class Console:
    """A console as step 3 of docs/PLAN-DEUX-CONSOLES.md makes them: its own
    copy of each save, the version it comes from, and the rule: send what was
    played, take what is newer, never write over what was not sent."""

    def __init__(self, case, name, member):
        self.case, self.key, self.member = case, case.console(name), member
        self.files, self.base, self.sent = {}, {}, {}      # system/file -> bytes, version, bytes sent or taken

    def call(self, method, path, *a, **k):
        return self.case.v1(method, "family/saves" + path, self.key, *a, **k)

    def path(self, save):
        return "/%s/%s" % (self.member, save)

    def play(self, save, data):
        self.files[save] = data

    def sync(self, cut=None):
        """cut: "sent", the save arrives and the answer is lost; "before", nothing goes."""
        for save, data in list(self.files.items()):
            if data == self.sent.get(save):
                continue
            if cut == "before":
                return
            h = {"X-Mtime": "1764590000000"}
            if self.base.get(save):
                h["X-Version"] = self.base[save]
            status, _, body = self.call("PUT", self.path(save), data, h)
            self.case.assertEqual(status, 200, body)
            if cut == "sent":
                return
            self.base[save], self.sent[save] = json.loads(body)["version"], data
        for s in json.loads(self.call("GET", "")[2])["saves"]:
            save = s["system"] + "/" + s["file"]
            if s["member"] != self.member or self.files.get(save) != self.sent.get(save):
                continue
            if any(v["id"] == self.base.get(save) for v in s["conflicts"]):
                continue                                    # its own waits for the family's choice
            if not s["head"]:
                self.files.pop(save, None)
                self.sent.pop(save, None)
                self.base.pop(save, None)
            elif s["head"]["id"] != self.base.get(save):
                status, headers, body = self.call("GET", self.path(save))
                self.case.assertEqual(status, 200)
                self.files[save] = self.sent[save] = body
                self.base[save] = headers["X-Version"]


class FamilySavesTest(ServerCase):
    SAVE = "gc/mario-kart.srm"

    def setUp(self):
        super().setUp()
        self.member = m.add_member("Léa", "pink")["id"]

    def item(self, save=SAVE):
        found = [s for s in m.family_saves(self.member, history=True) if s["system"] + "/" + s["file"] == save]
        return found[0] if found else None

    def content(self, vid, save=SAVE):
        return self.owner("GET", "members/%s/saves/%s/%s" % (self.member, save, vid), change=False)[2]

    def choose(self, version, base, save=SAVE):
        system, file = save.split("/")
        return self.owner("POST", "members/%s/saves" % self.member,
                          {"system": system, "file": file, "version": version, "from": base})[0]

    def two(self):
        return Console(self, "salon", self.member), Console(self, "redmi", self.member)

    def test_a_game_goes_on_elsewhere(self):
        a, b = self.two()
        a.play(self.SAVE, b"one")
        a.sync()
        b.sync()
        self.assertEqual(b.files[self.SAVE], b"one")
        b.play(self.SAVE, b"two")
        b.sync()
        a.sync()
        self.assertEqual(a.files[self.SAVE], b"two")
        self.assertEqual([v["console"] for v in self.item()["versions"]], ["redmi", "salon"])
        self.assertEqual(self.item()["conflicts"], [])

    def test_same_name_on_two_systems(self):
        a, b = self.two()
        a.play("gb/tetris.srm", b"gb")
        a.play("nes/tetris.srm", b"nes")
        a.sync()
        b.sync()
        self.assertEqual(b.files, {"gb/tetris.srm": b"gb", "nes/tetris.srm": b"nes"})

    def test_both_moved_on(self):
        a, b = self.two()
        a.play(self.SAVE, b"one")
        a.sync()
        b.sync()
        a.play(self.SAVE, b"a's")
        b.play(self.SAVE, b"b's")
        a.sync()
        b.sync()
        a.sync()
        s = self.item()
        self.assertEqual((self.content(s["head"]["id"]), [self.content(c["id"]) for c in s["conflicts"]]), (b"a's", [b"b's"]))
        self.assertEqual((a.files[self.SAVE], b.files[self.SAVE]), (b"a's", b"b's"))      # each plays on with its own
        b.play(self.SAVE, b"b's, later")
        b.sync()
        s = self.item()
        self.assertEqual([self.content(c["id"]) for c in s["conflicts"]], [b"b's, later"])    # still one to choose
        # It cannot be deleted before the choice; a choice made on an old view is refused.
        self.assertEqual(a.call("DELETE", a.path(self.SAVE), None, {"X-Version": s["head"]["id"]})[0], 409)
        self.assertEqual(self.choose(s["conflicts"][0]["id"], "20260101-000000-00000000"), 409)
        self.assertEqual(self.choose(s["conflicts"][0]["id"], s["head"]["id"]), 200)
        a.sync()
        b.sync()
        self.assertEqual((a.files[self.SAVE], b.files[self.SAVE]), (b"b's, later",) * 2)
        self.assertIn(b"a's", [self.content(v["id"]) for v in self.item()["versions"]])

    def test_a_console_chooses(self):
        a, b = self.two()
        a.play(self.SAVE, b"a's")
        b.play(self.SAVE, b"b's")
        a.sync()
        b.sync()
        s = self.item()
        self.assertEqual(b.call("POST", b.path(self.SAVE), {"version": s["conflicts"][0]["id"], "from": s["head"]["id"]})[0], 200)
        a.sync()
        self.assertEqual(a.files[self.SAVE], b"b's")

    def test_answer_lost(self):
        a, b = self.two()
        a.play(self.SAVE, b"one")
        a.sync(cut="sent")
        a.sync()
        self.assertEqual(len(self.item()["versions"]), 1)          # sent twice, there once
        b.sync()
        a.play(self.SAVE, b"two")
        a.sync(cut="sent")
        b.sync()
        b.play(self.SAVE, b"three")
        b.sync()
        a.sync()                                                   # not a conflict: b went on from it
        self.assertEqual(a.files[self.SAVE], b"three")
        self.assertEqual(self.item()["conflicts"], [])

    def test_past_version_put_back(self):
        a, b = self.two()
        for data in (b"one", b"two", b"three"):
            a.play(self.SAVE, data)
            a.sync()
        b.sync()
        s = self.item()
        old = next(v["id"] for v in s["versions"] if self.content(v["id"]) == b"one")
        self.assertEqual(self.choose(old, s["head"]["id"]), 200)
        a.sync()
        b.sync()
        self.assertEqual((a.files[self.SAVE], b.files[self.SAVE]), (b"one", b"one"))
        a.play(self.SAVE, b"four")
        a.sync()
        self.assertEqual((self.item()["conflicts"], len(self.item()["versions"])), ([], 4))

    def test_deleted_everywhere_unless_played(self):
        a, b = self.two()
        a.play(self.SAVE, b"one")
        a.sync()
        b.sync()
        self.assertEqual(a.call("DELETE", a.path(self.SAVE), None, {"X-Version": a.base[self.SAVE]})[0], 200)
        b.sync()
        self.assertNotIn(self.SAVE, b.files)
        self.assertEqual(self.choose(self.item()["versions"][0]["id"], None), 200)      # and back
        b.sync()
        self.assertEqual(b.files[self.SAVE], b"one")
        a.sync()
        b.play(self.SAVE, b"two")
        self.assertEqual(a.call("DELETE", a.path(self.SAVE), None, {"X-Version": a.base[self.SAVE]})[0], 200)
        b.sync()
        a.sync()
        self.assertEqual(a.files[self.SAVE], b"two")
        # A console that does not know the newest cannot delete it.
        self.assertEqual(a.call("DELETE", a.path(self.SAVE), None, {"X-Version": "old"})[0], 409)

    def test_index_damaged(self):
        a, b = self.two()
        for data in (b"one", b"two"):
            a.play(self.SAVE, data)
            a.sync()
        folder = m.family_save_dir(self.member, *self.SAVE.split("/"))
        for damage in ("{", None):
            index = os.path.join(folder, "index.json")
            os.remove(index)
            if damage:
                with open(index, "w") as f:
                    f.write(damage)
            self.assertLessEqual({b"one", b"two"}, {self.content(v["id"]) for v in self.item()["versions"]})
            a.play(self.SAVE, b"after " + str(damage).encode())
            a.sync()
            self.assertEqual(len(m.read_family_save(folder)["versions"]), 3 if damage else 4)

    def test_thinned_but_never_what_counts(self):
        a, b = self.two()
        a.play(self.SAVE, b"first")
        a.sync()
        b.play(self.SAVE, b"waits")
        b.sync()
        for n in range(30):
            a.play(self.SAVE, b"%d" % n)
            a.sync()
        s = self.item()
        self.assertLess(len(s["versions"]), 15)
        self.assertEqual([self.content(c["id"]) for c in s["conflicts"]], [b"waits"])
        folder = m.family_save_dir(self.member, *self.SAVE.split("/"))
        self.assertEqual(len(os.listdir(folder)), len(s["versions"]) + 1)

    def test_refused(self):
        a, _ = self.two()
        ok = {"X-Mtime": "1"}
        for path in ("/%s/gc/a.state" % self.member, "/%s/gc/a.srm.png" % self.member, "/%s/../a.srm" % self.member,
                     "/%s/GC/a.srm" % self.member, "/%s/gc/.srm" % self.member, "/m-nobody/gc/a.srm", "/%s/a.srm" % self.member):
            self.assertEqual(a.call("PUT", path, b"x", ok)[0], 404, path)
        self.assertEqual(a.call("PUT", a.path(self.SAVE), b"x", {"X-Mtime": str(2 ** 70)})[0], 400)
        self.assertEqual(a.call("PUT", a.path(self.SAVE), b"x")[0], 400)
        self.assertEqual(call("GET", self.pub + "/v1/family/saves", None, {"Authorization": "Bearer no"})[0], 401)
        self.assertEqual(self.choose("x", None), 404)
        self.assertFalse(os.path.exists(os.path.join(self.data, "family-saves")))

    def test_member_removed_saves_aside(self):
        a, _ = self.two()
        a.play(self.SAVE, b"one")
        a.sync()
        m.remove_member(self.member)
        self.assertEqual(json.loads(a.call("GET", "")[2])["saves"], [])
        aside = os.path.join(self.data, "family-saves-removed")
        self.assertTrue(os.path.isdir(os.path.join(aside, os.listdir(aside)[0], self.member, self.SAVE)))

    def test_todays_consoles_unchanged(self):
        a, _ = self.two()
        a.play(self.SAVE, b"one")
        a.sync()
        self.put_save(a.key, "leo/zelda.srm", b"x")
        self.assertEqual([f["path"] for f in json.loads(self.v1("GET", "saves", a.key)[2])["files"]], ["leo/zelda.srm"])

    def test_two_consoles_for_long(self):
        """Any order of plays, syncs, cuts, choices and deletions: nothing sent is
        ever lost, nothing played is ever written over, and all agree at the end."""
        saves = ("gc/a.srm", "gb/a.srm", "nds/b.sav")
        with mock.patch.object(m, "VERSIONS_NEWEST", 10 ** 6):
            for seed in range(12):
                rng = random.Random(seed)
                self.member = m.add_member("Membre %d" % seed, "blue")["id"]
                pair = [Console(self, "s%d-%d" % (seed, i), self.member) for i in (0, 1)]
                arrived = set()
                for n in range(60):
                    c, save = rng.choice(pair), rng.choice(saves)
                    act = rng.choice(("play", "play", "sync", "sync", "sent", "before", "choose", "delete"))
                    if act == "play":
                        c.play(save, b"%d/%d" % (seed, n))
                    elif act == "choose" and self.item(save):
                        s = self.item(save)
                        self.choose(rng.choice(s["versions"])["id"], s["head"] and s["head"]["id"], save)
                    elif act == "delete" and c.base.get(save) and c.files.get(save) == c.sent.get(save):
                        if c.call("DELETE", c.path(save), None, {"X-Version": c.base[save]})[0] == 200:
                            c.files.pop(save), c.sent.pop(save), c.base.pop(save)
                    elif act in ("sync", "sent", "before"):
                        unsent = {k: v for k, v in c.files.items() if v != c.sent.get(k)}
                        c.sync(None if act == "sync" else act)
                        for k, v in unsent.items():
                            self.assertTrue(c.files.get(k) == v or c.sent.get(k) == c.files.get(k), (seed, n))
                            if act == "sync":
                                arrived.add((k, v))
                kept = {(k, self.content(v["id"], k)) for k in saves if self.item(k) for v in self.item(k)["versions"]}
                self.assertLessEqual(arrived, kept, seed)
                for c in pair:
                    c.sync()
                for save in saves:
                    s = self.item(save)
                    if s and s["conflicts"]:
                        self.assertEqual(self.choose(s["conflicts"][0]["id"], s["head"]["id"], save), 200)
                for c in pair:
                    c.sync()
                self.assertEqual(pair[0].files, pair[1].files, seed)


class LostProfileTest(ServerCase):
    def test_deleted_profile_back(self):
        key = self.console()
        leo, tom = {"id": "leo", "name": "Léo"}, {"id": "tom", "name": "Tom", "color": "blue"}
        self.v1("PUT", "profiles", key, [leo, tom])
        self.v1("PUT", "profiles", key, [leo])
        def lost():
            return [(p["id"], p["back"]) for p in json.loads(self.owner("GET", "consoles/salon/files", change=False)[2])["lost"]]
        self.assertEqual(lost(), [("tom", False)])
        self.assertEqual(self.owner("POST", "consoles/salon/profile-back", {"id": "nobody"})[0], 404)
        self.assertEqual(self.owner("POST", "consoles/salon/profile-back", {"id": "tom"})[0], 200)
        self.assertEqual(lost(), [("tom", True)])
        self.v1("PUT", "profiles", key, [dict(leo, color="red")])       # not taken yet: still offered
        self.assertEqual(json.loads(self.v1("GET", "profiles", key)[2])[1], tom)
        self.v1("PUT", "profiles", key, [leo, tom])
        self.assertEqual(lost(), [])
        self.assertEqual(json.loads(self.v1("GET", "profiles", key)[2]), [leo, tom])


# ---------------------------------------------------------------- Library ----

class LibraryTest(ServerCase):
    def test_add_list_cover_remove(self):
        key = self.console()
        self.assertEqual(self.owner("PUT", "library/tetris.mgame", package(cover=True))[0], 200)
        self.assertEqual(self.owner("PUT", "library/z3ro.mapp", package("z3ro", "Z3RO", "app", extra={"dock": True}))[0], 200)
        self.assertIs(next(i for i in m.library_items() if i["id"] == "z3ro")["dock"], True)   # for the TV only
        m.library_remove("z3ro.mapp")
        self.assertEqual(self.owner("PUT", "library/elon.mapp", package("elon", "Elon", "app"))[0], 200)
        got = json.loads(self.v1("GET", "library", key)[2])
        items, space = got["items"], got["space"]
        self.assertEqual(space["games"], len(package(cover=True)))              # the games only, not the apps
        self.assertTrue(0 < space["free"] <= space["total"])
        # One that cannot be read is said by the checks; the others still show.
        real = m.zipfile.ZipFile
        m.library_cache.clear()

        def closed(path, *a):
            if str(path).endswith("elon.mapp"):
                raise PermissionError(13, "Permission denied")
            return real(path, *a)
        with mock.patch.object(m.zipfile, "ZipFile", closed):
            self.assertEqual([i["id"] for i in m.library_items()], ["tetris"])
            self.assertIn("cannot be read", m.library_report()[1][0]["error"])
        self.assertEqual(sorted(i["file"] for i in items), ["elon.mapp", "tetris.mgame"])
        tetris = next(i for i in items if i["id"] == "tetris")
        self.assertEqual((tetris["platform"], tetris["year"]), ("gb", "1989"))
        self.assertTrue(tetris["cover"] > 0)
        status, headers, body = self.v1("GET", "library/tetris.mgame/cover", key)
        self.assertEqual((status, headers["Content-Type"], body[:4]), (200, "image/png", b"\x89PNG"))
        self.assertEqual(self.v1("GET", "library/tetris.mgame", key)[2], package(cover=True))
        self.assertEqual(self.owner("DELETE", "library/tetris.mgame")[0], 200)
        self.assertEqual(self.v1("GET", "library/tetris.mgame", key)[0], 404)
        self.assertTrue(os.path.isdir(os.path.join(self.data, "library-removed")))

    def test_invalid_packages_refused(self):
        cases = {
            "tetris.mgame": b"not a zip",
            "other.mgame": package(),                             # its id is tetris
            "nogame.mgame": package("nogame", rom="missing.gb", extra={"rom": "absent.gb"}),
            "Bad Name.mgame": package(),
            "noweb.mapp": package("noweb", "No web", "app", extra={"url": "ftp://x"}),
            "nopage.mapp": package("nopage", "No page", "app", extra={"url": "", "start": "index.html"}),
        }
        for file, data in cases.items():
            self.assertIn(self.owner("PUT", "library/" + file.replace(" ", "%20"), data)[0], (400, 404), file)
        self.assertEqual(m.library_items(), [])

    def test_app_carried_in_its_package(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("app.json", json.dumps({"id": "mcu", "name": "MCU", "start": "index.html", "pad": "game"}))
            z.writestr("web/index.html", "<!doctype html>")
        self.assertEqual(self.owner("PUT", "library/mcu.mapp", b.getvalue())[0], 200)
        self.assertEqual([(i["id"], i["kind"]) for i in m.library_items()], [("mcu", "app")])

    def test_bare_game_wrapped_without_network(self):
        status, _, body = self.owner("PUT", "library/rom/Super%20Jeu.gb?name=Super%20Jeu", b"\x00" * 1024)
        self.assertEqual(status, 200, body)
        item = json.loads(body)
        self.assertEqual((item["id"], item["name"], item["platform"]), ("super-jeu", "Super Jeu", "gb"))

    def test_the_same_name_on_two_consoles(self):
        """Tetris.gb beside Tetris.nes: neither takes the other's place."""
        ids = []
        for name in ("Tetris.nes", "Tetris.gb", "Tetris.gb"):       # the last one: the same game again, replaced
            status, _, body = self.owner("PUT", "library/rom/" + name, name.encode() * 200)
            self.assertEqual(status, 200, body)
            ids.append(json.loads(body)["id"])
        self.assertEqual(ids, ["tetris", "tetris-gb", "tetris-gb"])
        self.assertEqual([(i["id"], i["platform"]) for i in m.library_items()], [("tetris-gb", "gb"), ("tetris", "nes")])
        status, _, body = self.owner("PUT", "library/tetris.mgame", package("tetris", rom="tetris.gb", extra={"platform": "gb"}))
        self.assertEqual(status, 400, body)                          # a package made elsewhere: refused, nothing lost
        self.assertEqual({i["id"]: i["platform"] for i in m.library_items()}["tetris"], "nes")

    def test_wrap_from_files_and_zip(self):
        d = tempfile.mkdtemp(dir=self.data)
        rom = os.path.join(d, "Mon Jeu.sfc")
        with open(rom, "wb") as f:
            f.write(b"\x01" * 512 + b"\x02" * 4096)          # a copier header: two CRCs tried
        out = os.path.join(d, "out.mgame")
        file, package, info = m.wrap_rom(rom, "Mon Jeu.sfc", log=lambda x: None, out=out)
        self.assertEqual((file, package, info["platform"]), ("mon-jeu.mgame", None, "snes"))
        self.assertEqual(m.read_package(out, file)["id"], "mon-jeu")
        with zipfile.ZipFile(out) as z:
            self.assertEqual(len(z.read("mon-jeu.sfc")), 4608)
        self.assertEqual(m.crc32_of(rom, 512), m.crc32_of(b"\x02" * 4096))
        zipped = os.path.join(d, "jeu.zip")
        with zipfile.ZipFile(zipped, "w") as z:
            z.write(rom, "Mon Jeu.sfc")
        file, _, _ = m.wrap_rom(zipped, "jeu.zip", log=lambda x: None, out=out)
        self.assertEqual(file, "mon-jeu.mgame")
        self.assertEqual(sorted(os.listdir(d)), ["Mon Jeu.sfc", "jeu.zip", "out.mgame"])   # nothing left behind

    def test_a_gamecube_disc(self):
        """Known by its number, in the disc's own first bytes; its title from the Redump list."""
        disc = (b"GTST01" + b"\0" * 22 + b"\xc2\x33\x9f\x3d" + b"A TEST").ljust(128, b"\0")
        rvz = b"RVZ\x01" + b"\0" * 0x54 + disc + os.urandom(4096)
        cache = os.path.join(m.DATA, "cache")
        os.makedirs(cache, exist_ok=True)
        with open(os.path.join(cache, "redump - Nintendo - GameCube.dat"), "w") as f:
            for region, serial in (("Korea", "GTSE-KOR"), ("USA", "GTSE-USA"), ("Europe, Australia", "GTST-EUR")):
                f.write('game (\n\tname "Test, The (%s)"\n\tserial "DL-DOL-%s"\n)\n' % (region, serial))
        _, package, info = m.wrap_rom(rvz, "test.rvz", log=lambda x: None)
        self.assertEqual((info["platform"], info["rom"], info["name"]), ("gc", "test.rvz", "The Test"))
        with open(os.path.join(cache, "redump - Nintendo - GameCube.dat")) as f:
            self.assertEqual(m.disc_title(f.read(), "GTSE"), "Test, The (USA)")
        self.assertEqual(m.disc_id(disc, ".iso"), ("gc", "GTST"))
        wii = (b"RTSP01" + b"\0" * 18 + b"\x5d\x1c\x9e\xa3").ljust(300, b"\0")
        with open(os.path.join(cache, "redump - Nintendo - Wii.dat"), "w") as f:
            f.write('game (\n\tname "Test Wii (Europe)"\n\tserial "RVL-RTSP-EUR"\n)\n')
        _, _, info = m.wrap_rom(wii, "wii.iso", log=lambda x: None)
        self.assertEqual((info["platform"], info["rom"], info["name"]), ("wii", "wii.iso", "Test Wii"))
        for bad in (b"RVZ\x01" + os.urandom(300), b"", os.urandom(300)):
            with self.assertRaises(ValueError):
                m.wrap_rom(bad, "test.rvz", log=lambda x: None)
        out = os.path.join(self.data, "t.mgame")
        with open(out, "wb") as f:
            f.write(package)
        src = os.path.join(self.data, "t.rvz")
        with open(src, "wb") as f:
            f.write(rvz)
        m.wrap_rom(src, "test.rvz", log=lambda x: None, out=out)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.getinfo("test.rvz").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(z.read("test.rvz"), rvz)

    def test_broken_file_reported(self):
        os.makedirs(os.path.join(self.data, "library"))
        with open(os.path.join(self.data, "library", "bad.mgame"), "wb") as f:
            f.write(b"junk")
        items, broken = m.library_report()
        self.assertEqual((items, [b["file"] for b in broken]), ([], ["bad.mgame"]))


# -------------------------------------------------------------- Owner API ----

class OwnerApiTest(ServerCase):
    def test_only_localhost_names(self):
        self.assertEqual(call("GET", self.adm + "/api/version", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(json.loads(call("GET", self.adm + "/api/version")[2]), {"version": m.VERSION})

    def test_changes_need_the_header(self):
        self.console()
        self.assertEqual(self.owner("DELETE", "consoles/salon", change=False)[0], 403)
        self.assertEqual(self.owner("DELETE", "consoles/salon")[0], 200)

    def test_console_list_and_files(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"one")
        consoles = json.loads(self.owner("GET", "consoles", change=False)[2])
        self.assertEqual([(c["name"], c["saves"], c["linked"]) for c in consoles], [("salon", 1, True)])
        self.assertIsNotNone(consoles[0]["seen"])
        files = json.loads(self.owner("GET", "consoles/salon/files", change=False)[2])
        self.assertEqual(files["saves"][0]["path"], "leo/zelda.srm")
        status, _, body = self.owner("GET", "consoles/salon/download/saves/leo/zelda.srm", change=False)
        self.assertEqual((status, body), (200, b"one"))
        self.assertEqual(self.owner("GET", "consoles/salon/download/saves/../consoles.json", change=False)[0], 404)

    def test_add_console_returns_key_once(self):
        status, _, body = self.owner("POST", "consoles", {"name": "chambre"})
        key = json.loads(body)["key"]
        self.assertEqual(self.v1("GET", "hello", key)[0], 200)


# --------------------------------------------------------------- Web page ----

class WebPageTest(ServerCase):
    def test_off_until_the_first_link(self):
        status, _, body = call("GET", self.pub + "/admin/")
        self.assertIn("coupée".encode("utf-8"), body)
        self.assertEqual(self.web("GET", "me", change=False)[0], 404)        # the API too
        self.assertEqual(self.web("POST", "login", {"token": "x"})[0], 404)

    def test_link_signs_in_once(self):
        link = m.new_admin_link(self.pub)
        token = link.split("login=", 1)[1]
        status, headers, _ = call("POST", self.pub + "/admin/api/login", {"token": token, "device": "phone"})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        for flag in ("HttpOnly", "Secure", "SameSite=Strict", "Path=/admin"):
            self.assertIn(flag, cookie)
        self.assertEqual(call("POST", self.pub + "/admin/api/login", {"token": token})[0], 401)
        me = json.loads(self.web("GET", "me", cookie={"Cookie": cookie.split(";")[0]}, change=False)[2])
        self.assertEqual((me["device"], me["version"]), ("phone", m.VERSION))

    def test_expired_link_refused(self):
        token = m.new_admin_link(self.pub).split("login=", 1)[1]
        web = m.read_web()
        web["links"][0]["expires"] = time.time() - 1
        m.write_web(web)
        self.assertEqual(call("POST", self.pub + "/admin/api/login", {"token": token})[0], 401)

    def test_page_icons_manifest(self):
        m.new_admin_link(self.pub)
        status, headers, body = call("GET", self.pub + "/admin/")
        self.assertEqual(status, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertIn(b"maOS Admin", body)
        self.assertEqual(call("GET", self.pub + "/admin")[0], 200)            # redirected to /admin/
        self.assertEqual(json.loads(call("GET", self.pub + "/admin/manifest.json")[2])["start_url"], "/admin/")
        self.assertEqual(call("GET", self.pub + "/admin/icon-192.png")[2][:4], b"\x89PNG")

    def test_admin_scripts(self):
        m.new_admin_link(self.pub)
        status, headers, body = call("GET", self.pub + "/admin/js/cable.js")
        self.assertEqual((status, headers["Content-Type"]), (200, "text/javascript; charset=utf-8"))
        self.assertIn(b"export function start", body)
        for bad in ("/admin/js/../maos-server.py", "/admin/js/nope.js", "/admin/js/Codes.js", "/admin/js/x.py"):
            self.assertEqual(call("GET", self.pub + bad)[0], 404, bad)

    def test_api_needs_a_session(self):
        m.new_admin_link(self.pub)
        self.assertEqual(self.web("GET", "consoles", change=False)[0], 401)
        self.assertEqual(self.web("GET", "consoles", cookie={"Cookie": "maos_admin=nope"}, change=False)[0], 401)

    def test_owner_routes_through_the_page(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"one")
        c = self.sign_in()
        consoles = json.loads(self.web("GET", "consoles", cookie=c, change=False)[2])
        self.assertEqual(consoles[0]["name"], "salon")
        self.assertEqual(self.web("GET", "consoles/salon/download/saves/leo/zelda.srm", cookie=c, change=False)[2], b"one")
        self.assertEqual(self.web("PUT", "library/tetris.mgame", package(), cookie=c)[0], 200)
        self.assertEqual(self.web("GET", "library", cookie=c, change=False)[0], 200)

    def test_no_console_linked_from_the_page(self):
        c = self.sign_in()
        status, _, body = self.web("POST", "consoles", {"name": "x"}, cookie=c)
        self.assertEqual(status, 403)
        self.assertNotIn("x", m.read_consoles())

    def test_changes_need_the_header(self):
        self.console()
        c = self.sign_in()
        self.assertEqual(self.web("DELETE", "consoles/salon", cookie=c, change=False)[0], 403)
        self.assertIn("salon", m.read_consoles())

    def test_sessions_revoke_logout_off(self):
        a = self.sign_in("a")
        b = self.sign_in("b")
        sessions = json.loads(self.web("GET", "sessions", cookie=a, change=False)[2])
        self.assertEqual(sorted(s["device"] for s in sessions), ["a", "b"])
        self.assertNotIn("hash", sessions[0])
        sid_b = next(s["id"] for s in sessions if s["device"] == "b")
        self.assertEqual(self.web("DELETE", "sessions/" + sid_b, cookie=a)[0], 200)
        self.assertEqual(self.web("GET", "me", cookie=b, change=False)[0], 401)
        self.assertEqual(self.web("POST", "logout", cookie=a)[0], 200)
        self.assertEqual(self.web("GET", "me", cookie=a, change=False)[0], 401)
        c = self.sign_in("c")
        web = m.read_web()
        web["enabled"] = False
        m.write_web(web)
        self.assertEqual(self.web("GET", "me", cookie=c, change=False)[0], 404)

    def test_sessions_stored_hashed(self):
        c = self.sign_in()
        token = c["Cookie"].split("=", 1)[1]
        with open(os.path.join(self.data, "admin.json")) as f:
            self.assertNotIn(token, f.read())
        self.assertEqual(os.stat(os.path.join(self.data, "admin.json")).st_mode & 0o777, 0o600)

    def test_too_many_sign_in_tries_wait(self):
        m.new_admin_link(self.pub)
        for i in range(10):
            self.assertEqual(call("POST", self.pub + "/admin/api/login", {"token": "bad%d" % i})[0], 401)
        self.assertEqual(call("POST", self.pub + "/admin/api/login", {"token": "bad"})[0], 429)
        # A signed-in device and the consoles are not blocked by it.
        token = m.new_admin_link(self.pub).split("login=", 1)[1]
        m.web_failures.clear()
        status, headers, _ = call("POST", self.pub + "/admin/api/login", {"token": token})
        c = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        for i in range(10):
            call("POST", self.pub + "/admin/api/login", {"token": "bad%d" % i})
        self.assertEqual(self.web("GET", "me", cookie=c, change=False)[0], 200)
        self.assertEqual(self.v1("GET", "hello", self.console())[0], 200)

    def test_stale_cookie_cleared_not_counted(self):
        m.new_admin_link(self.pub)
        for _ in range(20):                      # a revoked phone opened again and again
            status, headers, _ = self.web("GET", "me", cookie={"Cookie": "maos_admin=old"}, change=False)
            self.assertEqual(status, 401)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        token = m.new_admin_link(self.pub).split("login=", 1)[1]
        self.assertEqual(call("POST", self.pub + "/admin/api/login", {"token": token})[0], 200)

    def test_console_names_checked(self):
        self.put_save(self.console(), "leo/zelda.srm", b"one")          # consoles/ exists, as on a real server
        c = self.sign_in()
        os.makedirs(os.path.join(self.data, "saves", "a"), exist_ok=True)
        with open(os.path.join(self.data, "saves", "a", "b.srm"), "wb") as f:
            f.write(b"outside")
        for name in ("..", "..%2F..", "..%2Fconsoles%2Fsalon", "Salon"):
            self.assertEqual(self.web("GET", "consoles/%s/download/saves/a/b.srm" % name, cookie=c, change=False)[0], 404, name)
            self.assertEqual(self.web("GET", "consoles/%s/files" % name, cookie=c, change=False)[0], 404, name)
            self.assertEqual(self.owner("POST", "consoles/%s/undelete" % name, {"path": "20260101-000000/a/b.srm"})[0], 404, name)

    def test_check_in_french(self):
        self.console()
        c = self.sign_in()
        results = json.loads(self.web("GET", "check", cookie=c, change=False)[2])["results"]
        self.assertTrue(all(len(r["fr"]) == 2 for r in results))
        self.assertIn("Les consoles peuvent joindre le service", [r["fr"][0] for r in results])


class UpdateTest(ServerCase):
    def test_state_and_request(self):
        c = self.sign_in()
        m.latest_cache.update(version=m.VERSION + 1)
        u = json.loads(self.web("GET", "update", cookie=c, change=False)[2])
        self.assertEqual((u["version"], u["latest"], u["possible"], u["pending"]), (m.VERSION, m.VERSION + 1, False, False))
        self.assertEqual(self.web("POST", "update", cookie=c)[0], 409)          # not set up: says how
        m.UPDATE_UNIT = os.path.join(self.data, "unit")
        open(m.UPDATE_UNIT, "w").close()
        self.assertEqual(self.web("POST", "update", cookie=c, change=False)[0], 403)   # the header, as any change
        self.assertEqual(self.web("POST", "update", cookie=c)[0], 202)
        self.assertTrue(os.path.exists(os.path.join(self.data, "update-request")))
        self.assertTrue(json.loads(self.web("GET", "update", cookie=c, change=False)[2])["pending"])

    def test_fresh_asks_github_again(self):
        asked = []

        def fake(req, timeout):
            asked.append(req.full_url)
            return io.BytesIO(b"#!/usr/bin/env python3\nVERSION = %d\n" % (m.VERSION + 1))
        real = m.urllib.request.urlopen
        m.urllib.request.urlopen = fake
        try:
            m.latest_cache.update(at=time.time() - 60, version=m.VERSION)       # a minute old
            self.assertEqual(m.latest_version(), m.VERSION)                    # cached for 10 minutes
            c = self.sign_in()
            u = json.loads(self.web("GET", "update?fresh=1", cookie=c, change=False)[2])
            self.assertEqual(u["latest"], m.VERSION + 1)                       # asked again
            n = len(asked)
            self.assertEqual(m.latest_version(fresh=True), m.VERSION + 1)      # not again within 30 s
            self.assertEqual(len(asked), n)
        finally:
            m.urllib.request.urlopen = real

    def test_only_a_version_whose_tests_passed(self):
        tagged = set()

        def fake(req, timeout):
            ref = req.full_url.split("/")[5]
            if ref != "main" and int(ref.removeprefix("server-v")) not in tagged:
                raise urllib.error.HTTPError(req.full_url, 404, "no", {}, None)
            return io.BytesIO(b"VERSION = %d\n" % (m.VERSION + 2 if ref == "main" else int(ref.removeprefix("server-v"))))
        with mock.patch.object(m.urllib.request, "urlopen", fake):
            for more, want in ((set(), m.VERSION), ({m.VERSION + 1}, m.VERSION + 1), ({m.VERSION + 2}, m.VERSION + 2)):
                tagged |= more
                m.latest_cache.clear()
                self.assertEqual(m.latest_version(), want)

    def test_last_update_and_its_log(self):
        with open(os.path.join(self.data, "update.json"), "w") as f:
            json.dump({"at": "2026-12-02T10:00:00+00:00", "code": 1}, f)
        with open(os.path.join(self.data, "update.log"), "w") as f:
            f.write("".join("line %d\n" % i for i in range(50)))
        last = m.update_state()["last"]
        self.assertEqual(last["code"], 1)
        self.assertTrue(last["log"].startswith("line 20") and last["log"].endswith("line 49\n"))

    def test_check_says_a_newer_version(self):
        m.latest_cache.update(version=m.VERSION + 2)
        r = [x for x in m.run_checks() if x["key"] == "update"]
        self.assertEqual(r[0]["level"], "OK")
        self.assertIn(str(m.VERSION + 2), r[0]["fr"][0])

    def test_source_file(self):
        self.assertEqual(m.update_source(), m.update_source())               # defaults or the real file, never an error


# ---------------------------------------------------------------- Pairing ----

class LinkTest(ServerCase):
    """A console with no camera: it asks, maOS Admin says yes."""
    TV = "00112233445566778899aabbccddeeff"

    def setUp(self):
        super().setUp()
        m.links.clear()
        self.cookie = self.sign_in()

    def ask(self, device=TV):
        status, _, body = call("POST", self.pub + "/v1/link", {"device": device})
        return status, json.loads(body)

    def take(self, k, secret=None):
        status, _, body = call("GET", self.pub + "/v1/link/" + k["id"], headers={"Authorization": "Bearer " + (secret or k["secret"])})
        return status, json.loads(body)

    def yes(self, k, name):
        status, _, body = self.web("POST", "link/" + k["id"], {"name": name}, cookie=self.cookie)
        return status, json.loads(body)

    def test_asked_accepted_once(self):
        status, k = self.ask()
        self.assertEqual(status, 200)
        self.assertEqual(k["url"], self.pub + "/admin/#tv=" + k["id"])
        self.assertEqual(self.take(k), (200, {"state": "waiting"}))
        seen = json.loads(self.web("GET", "link/" + k["id"], cookie=self.cookie)[2])
        self.assertEqual((seen["code"], seen["console"]), (k["code"], None))
        self.assertEqual(self.take(k, "wrong")[0], 404)
        self.assertEqual(self.yes(k, "tele"), (200, {"console": "tele"}))
        self.assertEqual(self.yes(k, "autre")[0], 404)                 # said once
        self.assertEqual(self.take(k, "wrong")[0], 404)
        got = self.take(k)[1]
        self.assertEqual(got["console"], "tele")
        self.assertEqual(self.v1("GET", "hello", got["key"])[0], 200)
        self.assertEqual(self.take(k)[0], 404)                         # given once
        again = self.ask()[1]                                          # the same machine keeps its name
        self.assertEqual(self.yes(again, "autre"), (200, {"console": "tele"}))

    def test_never_another_consoles_name(self):
        key = self.console("salon")
        _, k = self.ask()
        self.assertEqual(self.yes(k, "salon")[0], 400)
        self.assertEqual(self.yes(k, "../x")[0], 400)
        self.assertEqual(self.take(k)[1], {"state": "waiting"})
        self.assertEqual(self.v1("GET", "hello", key)[0], 200)

    def test_only_the_admin_says_yes(self):
        _, k = self.ask()
        self.assertEqual(self.web("POST", "link/" + k["id"], {"name": "tele"})[0], 401)
        self.assertEqual(self.web("GET", "link/" + k["id"])[0], 401)

    def test_expired_and_limited(self):
        _, k = self.ask()
        m.links[k["id"]]["expires"] = time.time() - 1
        self.assertEqual(self.take(k)[0], 404)
        self.assertEqual(self.yes(k, "tele")[0], 404)
        self.assertEqual([self.ask()[0] for _ in range(9)], [200] * 8 + [429])


class PairingTest(ServerCase):
    def pair(self, code):
        return call("POST", self.pub + "/v1/pair", {"code": code})

    def test_code_gives_a_key_once(self):
        pid, code = m.new_pairing("salon")
        self.assertEqual(m.pairing_state(pid), ("waiting", None))
        status, _, body = self.pair(code)
        self.assertEqual(status, 200)
        got = json.loads(body)
        self.assertEqual(got["console"], "salon")
        self.assertEqual(self.v1("GET", "hello", got["key"])[0], 200)
        self.assertEqual(m.pairing_state(pid), ("done", "salon"))
        self.assertEqual(self.pair(code)[0], 401)                        # once
        with open(m.pair_file()) as f:
            self.assertNotIn(code, f.read())

    def test_known_name_gets_a_new_key_saves_stay(self):
        old = self.console("salon")
        self.put_save(old, "leo/zelda.srm", b"one")
        _, code = m.new_pairing("salon")
        new = json.loads(self.pair(code)[2])["key"]
        self.assertEqual(self.v1("GET", "hello", old)[0], 401)
        self.assertEqual(self.v1("GET", "saves/leo/zelda.srm", new)[2], b"one")

    PHONE = "0123456789abcdef0123456789abcdef"

    def test_same_phone_gets_its_console_back(self):
        old = self.console("salon")
        self.put_save(old, "leo/zelda.srm", b"one")
        self.v1("GET", "hello", old, headers={"X-Maos-Device": self.PHONE})      # the phone, noted
        m.write_consoles({})                                                    # its key lost
        pid, code = m.new_pairing("redmi")                                      # added again, other name
        got = json.loads(call("POST", self.pub + "/v1/pair", {"code": code, "device": self.PHONE})[2])
        self.assertEqual(got["console"], "salon")
        self.assertEqual(self.v1("GET", "saves/leo/zelda.srm", got["key"])[2], b"one")
        self.assertNotIn("redmi", m.read_consoles())
        self.assertEqual(m.pairing_state(pid), ("done", "salon"))

    def test_new_phone_gets_the_code_name(self):
        self.v1("GET", "hello", self.console("salon"), headers={"X-Maos-Device": self.PHONE})
        _, code = m.new_pairing("chambre")
        got = json.loads(call("POST", self.pub + "/v1/pair", {"code": code, "device": "fedcba9876543210"})[2])
        self.assertEqual(got["console"], "chambre")
        self.assertEqual(m.read_device("chambre"), "fedcba9876543210")

    def test_bad_phone_id_ignored(self):
        key = self.console("salon")
        self.v1("GET", "hello", key, headers={"X-Maos-Device": "../../etc"})
        self.assertEqual(m.read_device("salon"), "")
        self.assertIsNone(m.console_of_device("../../etc"))

    def test_expired_and_bad_codes(self):
        pid, code = m.new_pairing("salon")
        pairs = m.read_pairings()
        pairs[0]["expires"] = time.time() - 1
        m.write_pairings(pairs)
        self.assertEqual(self.pair(code)[0], 401)
        self.assertEqual(m.pairing_state(pid), ("expired", None))
        with self.assertRaises(ValueError):
            m.new_pairing("../x")
        self.assertEqual(call("POST", self.pub + "/v1/pair", b"not json")[0], 401)

    def test_tries_limited(self):
        for i in range(10):
            self.pair("bad%d" % i)
        _, code = m.new_pairing("salon")
        self.assertEqual(self.pair(code)[0], 429)

    def test_from_the_web_page(self):
        c = self.sign_in()
        status, _, body = self.web("POST", "pair", {"name": "chambre"}, cookie=c)
        self.assertEqual(status, 200, body)
        r = json.loads(body)
        self.assertTrue(r["url"].startswith(self.pub + "/pair#"))
        if shutil.which("qrencode"):
            self.assertIn("<svg", r["svg"])
        self.assertEqual(json.loads(self.web("GET", "pair/" + r["id"], cookie=c, change=False)[2])["state"], "waiting")
        self.pair(r["url"].split("#", 1)[1])
        self.assertEqual(json.loads(self.web("GET", "pair/" + r["id"], cookie=c, change=False)[2])["state"], "done")
        self.assertEqual(self.web("POST", "pair", {"name": "Bad Name"}, cookie=c)[0], 400)
        self.assertEqual(call("GET", self.pub + "/pair")[0], 200)          # a phone that opened the link


# ------------------------------------------------------------- HTTP bytes ----

class ConnectionTest(ServerCase):
    """What goes over one connection: a body never read must not become the next request."""

    def raw(self, data, wait=1.0):
        import socket
        port = self.public.server_address[1]
        with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
            sock.sendall(data)
            got, end = b"", time.time() + wait
            sock.settimeout(0.3)
            while time.time() < end:
                try:
                    chunk = sock.recv(65536)
                except socket.timeout:
                    continue
                if not chunk:
                    break
                got += chunk
        return got

    def test_unread_body_not_read_as_a_request(self):
        m.new_admin_link(self.pub)
        smuggled = b"GET /admin/manifest.json HTTP/1.1\r\nHost: x\r\n\r\n"
        for method, path in ((b"GET", b"/admin/"), (b"POST", b"/v1/hello"), (b"DELETE", b"/admin/api/x"),
                             (b"GET", b"/v1/hello")):
            req = (method + b" " + path + b" HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % len(smuggled)) + smuggled
            got = self.raw(req)
            self.assertEqual(got.count(b"HTTP/1.1 "), 1, (method, path, got[:300]))

    def test_chunked_refused(self):
        got = self.raw(b"PUT /v1/profiles HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\n"
                       b"2\r\n[]\r\n0\r\n\r\nGET /v1/hello HTTP/1.1\r\nHost: x\r\n\r\n")
        self.assertTrue(got.startswith(b"HTTP/1.1 411") or got.startswith(b"HTTP/1.0 411"), got[:100])
        self.assertEqual(got.count(b"HTTP/1."), 1)

    def test_keep_alive_without_body(self):
        key = self.console()
        req = b"GET /v1/hello HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer " + key.encode() + b"\r\n\r\n"
        self.assertEqual(self.raw(req * 2).count(b"HTTP/1.1 200"), 2)

    def test_head_sends_no_body(self):
        key = self.console()
        self.owner("PUT", "library/tetris.mgame", package())
        got = self.raw(b"HEAD /v1/library/tetris.mgame HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer "
                       + key.encode() + b"\r\n\r\n")
        self.assertTrue(got.startswith(b"HTTP/1.1 200"))
        self.assertTrue(got.endswith(b"\r\n\r\n"), got[-60:])


# ------------------------------------------------------- Checks and alerts ----

class ChecksTest(ServerCase):
    def levels(self):
        return {r["key"]: r["level"] for r in m.run_checks()}

    def test_running_server_is_fine(self):
        results = m.run_checks()
        self.assertFalse([r for r in results if r["level"] == "FAIL"], results)
        self.assertEqual(m.check_summary(results), "All good.")

    def test_silent_console_warned(self):
        self.console()
        old = (datetime.datetime.now().astimezone() - datetime.timedelta(days=9)).isoformat(timespec="seconds")
        os.makedirs(m.console_dir("salon"), exist_ok=True)
        with open(m.seen_file("salon"), "w") as f:
            json.dump({"seen": old, "upload": old}, f)
        self.assertEqual(self.levels().get("silent salon"), "WARN")

    def test_never_backed_up_warned(self):
        self.console()
        self.assertIn("console salon never backed up", self.levels())

    def test_down_server_fails(self):
        os.environ["MAOS_PORT"] = "1"
        os.environ["MAOS_ADMIN_PORT"] = "2"
        levels = [r["level"] for r in m.run_checks()]
        self.assertGreaterEqual(levels.count("FAIL"), 2)


class AlertsTest(ServerCase):
    """Alerts to a Discord webhook: the stand-in receiver counts as Discord."""

    def setUp(self):
        super().setUp()
        self.discord = Receiver()
        self.real = m.DISCORD
        m.DISCORD = re.compile("^" + re.escape(self.discord.url) + "$")
        m.write_atomic(m.notify_file(), json.dumps({"url": self.discord.url}).encode("utf-8"))

    def tearDown(self):
        m.DISCORD = self.real
        self.discord.close()
        super().tearDown()

    def result(self, key, level, what):
        return {"key": key, "level": level, "what": what, "hint": "", "fr": [what + " (fr)", "conseil"]}

    def embeds(self):
        return [json.loads(g["body"])["embeds"][0] for g in self.discord.got]

    def test_only_on_change(self):
        ok = [self.result("disk", "OK", "disk")]
        m.notify_changes(ok)
        self.assertEqual(self.discord.got, [])                              # first run, nothing wrong
        bad = [self.result("https", "FAIL", "https down")]
        m.notify_changes(bad)
        m.notify_changes(bad)                                              # same: nothing new
        self.assertEqual(len(self.discord.got), 1)
        m.notify_changes(ok)
        self.assertEqual(len(self.discord.got), 2)
        self.assertIn("Réglé : https down (fr)", self.embeds()[1]["description"])

    def test_retried_when_not_sent(self):
        self.discord.close()
        bad = [self.result("https", "FAIL", "https down")]
        m.notify_changes(bad)                                              # receiver gone: kept for later
        self.assertFalse(os.path.exists(os.path.join(self.data, "check-state.json")))

    def test_real_webhook_addresses(self):
        for ok in ("https://discord.com/api/webhooks/123/abc-DEF_9", "https://discordapp.com/api/webhooks/1/x",
                   "https://canary.discord.com/api/webhooks/1/x"):
            self.assertTrue(self.real.match(ok), ok)
        for bad in ("https://ntfy.sh/maos-x", "http://discord.com/api/webhooks/1/x", "https://discord.com.evil.org/api/webhooks/1/x",
                    "https://discord.com/api/webhooks/x/y"):
            self.assertFalse(self.real.match(bad), bad)

    def test_a_problem_then_fixed(self):
        m.new_admin_link("https://saves.example.org")
        bad = [{"key": "https", "level": "FAIL", "what": "https down", "hint": "", "fr": ["https en panne", "conseil"]}]
        m.notify_changes(bad)
        m.notify_changes([])
        first, second = (json.loads(g["body"]) for g in self.discord.got)
        self.assertEqual(self.discord.got[0]["type"], "application/json")
        self.assertTrue(self.discord.got[0]["agent"].startswith("DiscordBot ("))      # Discord turns away Python's own
        e = first["embeds"][0]
        self.assertEqual(e["title"], "Serveur maOS : 1 problème")
        self.assertIn("Problème : https en panne", e["description"])
        self.assertEqual(e["color"], 0xEF5A5A)
        self.assertEqual(e["url"], "https://saves.example.org/admin/")
        self.assertEqual(first["allowed_mentions"], {"parse": []})                   # never pings anyone
        self.assertEqual(second["embeds"][0]["color"], 0x34C27A)
        self.assertIn("Réglé : https en panne", second["embeds"][0]["description"])

    def test_the_page_sets_it_and_never_sees_it(self):
        c = self.sign_in()
        os.remove(m.notify_file())
        self.assertEqual(self.web("POST", "alerts", {"action": "discord", "url": "https://example.org/hook"}, cookie=c)[0], 400)
        code, _, body = self.web("POST", "alerts", {"action": "discord", "url": self.discord.url}, cookie=c)
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(self.discord.got[0]["body"])["embeds"][0]["title"], "Serveur maOS : alertes activées")
        got = json.loads(self.web("GET", "alerts", cookie=c, change=False)[2])
        self.assertEqual(got, {"discord": True})                                    # the webhook is a secret
        self.assertEqual(self.web("POST", "alerts", {"action": "test"}, cookie=c)[0], 200)

    def test_a_wrong_webhook_is_said_at_once(self):
        c = self.sign_in()
        self.discord.close()
        self.assertEqual(self.web("POST", "alerts", {"action": "discord", "url": self.discord.url}, cookie=c)[0], 502)
        self.assertFalse(os.path.exists(m.notify_file()))


# -------------------------------------------------------------------- CLI ----

class DriveTest(ServerCase):
    """The nightly copy to the owner's Google Drive, with a stand-in for Google."""

    def setUp(self):
        super().setUp()
        self.google = FakeGoogle()
        self.addCleanup(self.google.close)
        for name in ("GOOGLE_AUTH", "GOOGLE_API"):
            p = mock.patch.object(m, name, self.google.url)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch("builtins.print")              # the service's log
        p.start()
        self.addCleanup(p.stop)
        m.drive_asked.clear()

    def wait(self, true):
        end = time.time() + 10
        while not true():
            self.assertLess(time.time(), end, "never came")
            time.sleep(0.02)

    def linked(self):
        """A server already linked, nothing sent yet."""
        self.google.token = "lasting"
        m.write_private(m.drive_file(), {"client": CLIENT, "secret": SECRET, "token": "lasting", "since": m.iso_now()})

    def archive(self, name=None):
        f = [f for f in self.google.files.values() if f["parents"] and name in (None, f["name"])][-1]
        return tarfile.open(fileobj=io.BytesIO(f["data"]))

    def folder(self):
        return self.google.put("Sauvegardes maOS", props={"maos": "backups"})

    def day(self, n):
        return "maos-server-%s-040000.tar.gz" % (datetime.datetime.now() - datetime.timedelta(days=n)).strftime("%Y%m%d")

    def test_linked_from_the_page(self):
        c = self.sign_in()

        def state():
            return json.loads(self.web("GET", "drive", cookie=c)[2])
        self.assertEqual(self.web("GET", "drive")[0], 401)
        self.assertEqual([state()[k] for k in ("linked", "waiting", "last")], [False, None, None])
        self.assertEqual(self.web("POST", "drive", {"action": "now"}, cookie=c)[0], 409)
        self.google.answers = ["authorization_pending"] * 40
        self.assertEqual(self.web("POST", "drive", {"action": "link", "client": CLIENT, "secret": SECRET}, cookie=c)[0], 200)
        self.assertEqual(state()["waiting"]["url"], "https://www.google.com/device")
        self.wait(lambda: state()["last"])
        said = self.web("GET", "drive", cookie=c)[2].decode("utf-8")
        for secret in (SECRET, CLIENT, self.google.token):                      # never shown
            self.assertNotIn(secret, said)
        self.assertEqual((state()["linked"], state()["copies"], state()["problem"]), (True, 1, None))
        self.assertEqual(os.stat(m.drive_file()).st_mode & 0o777, 0o600)
        self.assertEqual(self.web("POST", "drive", {"action": "off"}, cookie=c)[0], 200)
        self.assertFalse(state()["linked"])
        self.assertFalse(os.path.exists(m.drive_file()))
        self.assertEqual(len(self.google.copies()), 1)                          # what is in Drive stays

    def test_a_wrong_access_is_said_at_once(self):
        c = self.sign_in()
        self.assertEqual(self.web("POST", "drive", {"action": "link", "client": "x", "secret": SECRET}, cookie=c)[0], 400)
        code, _, body = self.web("POST", "drive", {"action": "link", "client": "9" + CLIENT, "secret": SECRET}, cookie=c)
        self.assertEqual(code, 502)
        self.assertIn(b"invalid_client", body)
        m.ask_drive(CLIENT, SECRET + "x")                                        # Google says it only once the code is typed
        self.wait(lambda: m.drive_state()["refused"])
        self.assertIn("invalid_client", m.drive_state()["refused"])

    def test_refused_expired_cancelled(self):
        self.google.answers = ["access_denied"]
        m.ask_drive(CLIENT, SECRET)
        self.wait(lambda: m.drive_state()["refused"] == "refused at Google")
        self.google.answers = ["expired_token"]
        m.ask_drive(CLIENT, SECRET)
        self.wait(lambda: m.drive_state()["refused"] == "the code expired")
        self.google.scope = "openid"                                            # the Drive box left unticked
        m.ask_drive(CLIENT, SECRET)
        self.wait(lambda: "no access to Drive" in (m.drive_state()["refused"] or ""))
        self.google.scope = m.DRIVE_SCOPE
        self.google.answers = ["authorization_pending"] * 10 ** 5
        m.ask_drive(CLIENT, SECRET)
        self.web("POST", "drive", {"action": "cancel"}, cookie=self.sign_in())
        time.sleep(0.1)
        n = len(self.google.asked)
        time.sleep(0.2)
        self.assertEqual(len(self.google.asked), n)                             # Google is left alone
        self.assertIsNone(m.drive_state()["waiting"])
        self.assertFalse(os.path.exists(m.drive_file()))

    def test_slower_when_google_asks(self):
        self.google.answers = ["slow_down", "slow_down", "yes"]
        waited = []
        with mock.patch.object(m, "send_copy"), mock.patch.object(m.time, "sleep", waited.append):
            asked = {"code": "A", "url": "https://x", "until": time.time() + 99, "error": None}
            m.drive_asked.update(asked)
            m.wait_drive(CLIENT, SECRET, "device", asked, 5)
        self.assertEqual(waited, [5, 10, 15])

    def test_all_but_the_games(self):
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"level 3")
        mid = m.add_member("L\u00e9a", "pink")["id"]
        m.save_avatar(mid, PNG)
        for path in ("library/tetris.mgame", "library-removed/20260101-000000/old.mgame", "cache/list.dat", "consoles/salon/saves/leo/.up-half",
                     "library-before-fill/zelda.mgame", "aside/meteo.mapp"):
            m.write_atomic(os.path.join(self.data, path), b"x")
        os.makedirs(os.path.join(self.data, "consoles", "salon", "saves", "vide"))
        os.link(os.path.join(self.data, "consoles/salon/saves/leo/zelda.srm"), os.path.join(self.data, "zelda-too"))
        m.write_atomic(os.path.join(self.data, "drive.json.damaged"), b"a secret")
        self.linked()
        self.assertIsNone(m.send_copy())
        with self.archive() as tar:
            names = tar.getnames()
            self.assertEqual(tar.extractfile("maos-server/consoles/salon/saves/leo/zelda.srm").read(), b"level 3")
            self.assertEqual(tar.extractfile("maos-server/zelda-too").read(), b"level 3")
            self.assertTrue(tar.getmember("maos-server/zelda-too").isreg())
            self.assertEqual(tar.getmember("maos-server/consoles.json").mode & 0o777, 0o600)
        for there in ("maos-server", "maos-server/members.json", "maos-server/avatars/%s.png" % mid, "maos-server/consoles/salon/saves/vide"):
            self.assertIn(there, names)
        for n in names:
            self.assertNotRegex(n, r"library/|removed|mgame|mapp|cache|drive\.json|\.up-")

    def test_a_file_it_cannot_read(self):
        """Put there by another account: the rest leaves all the same, and it is told."""
        self.put_save(self.console(), "leo/zelda.srm", b"level 3")
        m.write_atomic(os.path.join(self.data, "notes", "mine.txt"), b"x")
        self.linked()
        real = open

        def refused(path, *a, **k):
            if str(path).endswith("mine.txt"):
                raise PermissionError(13, "Permission denied", path)
            return real(path, *a, **k)
        with mock.patch("builtins.open", refused):
            self.assertIsNone(m.send_copy())
        with self.archive() as tar:
            self.assertIn("maos-server/consoles/salon/saves/leo/zelda.srm", tar.getnames())

        def told():
            return [r["fr"][0] for r in m.run_checks() if r["key"] == "drive-unread"]
        self.assertIn("notes/mine.txt", told()[0])
        self.assertIsNone(m.send_copy())
        self.assertEqual(told(), [])                                            # readable again: no longer said

    @unittest.skipIf(os.name == "nt", "tar, sh")
    def test_put_back_on_another_machine(self):
        """As server/README.md says: unpacked over a server just installed."""
        key = self.console()
        self.put_save(key, "leo/zelda.srm", b"level 3")
        self.linked()
        m.send_copy()
        with tempfile.TemporaryDirectory() as lib:
            os.makedirs(os.path.join(lib, "maos-server"))
            f = [f for f in self.google.files.values() if f["parents"]][0]
            subprocess.run(["tar", "xzf", "-", "-C", lib], input=f["data"], check=True)
            shutil.rmtree(self.data)
            with mock.patch.object(m, "DATA", os.path.join(lib, "maos-server")):
                code, _, body = self.v1("GET", "saves/leo/zelda.srm", key)      # the console's own key still opens it
                self.assertEqual((code, body), (200, b"level 3"))
                self.assertEqual(self.put_save(key, "leo/zelda.srm", b"level 4", 1764590009999)[0], 200)
                self.assertEqual(m.read_drive(), {})                            # linked again in Reglages

    def test_nothing_new_nothing_sent(self):
        key = self.console()
        self.linked()
        m.send_copy()
        m.note_seen("salon")
        self.sign_in()
        time.sleep(1.1)                                                         # another second: another name
        self.assertIsNone(m.send_copy())
        self.assertEqual(len(self.google.copies()), 1)
        first = self.google.copies()
        self.put_save(key, "leo/zelda.srm", b"level 3")
        self.assertIsNone(m.send_copy())
        self.assertEqual(len(self.google.copies()), 1)                          # the same day: the last one stays
        self.assertNotEqual(self.google.copies(), first)
        for f in [f for f in self.google.files.values() if f["parents"]]:       # the owner erased it
            del self.google.files[f["id"]]
        time.sleep(1.1)
        m.send_copy()
        self.assertEqual(len(self.google.copies()), 1)

    def test_eleven_copies_at_most(self):
        """Every night for 100 days."""
        have, day = set(), datetime.date(2026, 9, 1)
        for n in range(100):
            have.add("maos-server-%s-040500.tar.gz" % (day + datetime.timedelta(days=n)).strftime("%Y%m%d"))
            have = m.kept_copies(have)
            self.assertLessEqual(len(have), 11)
        ages = [(day + datetime.timedelta(days=99) - datetime.datetime.strptime(x[12:20], "%Y%m%d").date()).days for x in sorted(have, reverse=True)]
        self.assertEqual(ages[:7], list(range(7)))
        self.assertEqual(len(ages), 11)
        self.assertGreaterEqual(ages[-1], 22)                                   # over three weeks back
        self.assertTrue(all(b - a <= 7 for a, b in zip(ages, ages[1:], strict=False)), ages)
        old = {"maos-server-2020010%d-040500.tar.gz" % n for n in range(1, 5)}
        self.assertEqual(m.kept_copies(old), old)                               # old, but the only ones there are

    def test_old_ones_erased_never_what_is_not_ours(self):
        folder = self.folder()
        for n in range(1, 60):
            self.google.put(self.day(n), [folder], b"old")
        self.google.put("photo.jpg", [folder], b"mine")
        self.google.page = 10
        self.linked()
        self.assertIsNone(m.send_copy())
        left = self.google.copies()
        self.assertEqual(len([n for n in left if n.startswith("maos-server-")]), 11)
        self.assertEqual(m.read_drive()["copies"], 11)
        self.assertIn("photo.jpg", left)
        self.assertEqual(sum(1 for f in self.google.files.values() if not f["parents"]), 1)      # the same folder

    def test_a_damaged_copy_erases_nothing(self):
        folder = self.folder()
        for n in range(1, 13):
            self.google.put(self.day(n), [folder], b"old")
        before = self.google.copies()
        self.google.damage = True
        self.linked()
        self.assertIn("damaged", str(m.send_copy()))
        self.assertEqual(self.google.copies(), before)
        self.google.damage = False
        self.assertIsNone(m.send_copy())
        self.assertIsNone(m.read_drive()["error"])

    def test_refusals_named(self):
        self.linked()

        def refuse(part, status, answer):
            self.google.refuse = {part: (status, answer)}
            m.send_copy()
            return m.read_drive()["error"][0]

        def drive(reason, status=403):
            return {"error": {"code": status, "errors": [{"reason": reason}]}}
        self.assertEqual(refuse("/token", 400, {"error": "invalid_grant"}), "access")
        self.assertTrue(m.drive_state()["again"])
        self.assertEqual(refuse("/drive/v3/files", 403, drive("accessNotConfigured")), "api")
        self.assertEqual(refuse("/upload", 403, drive("storageQuotaExceeded")), "full")
        self.assertEqual(refuse("PUT /session", 503, None), "other")
        self.assertEqual(m.drive_check()[0], "OK")                              # it may pass: not yet an alert
        self.google.refuse = {}
        with mock.patch.object(m, "GOOGLE_AUTH", "http://127.0.0.1:1"):
            self.assertEqual(m.send_copy().why, "other")
        with mock.patch.object(m, "make_copy", side_effect=OSError("No space left")):
            self.assertIn("No space left", str(m.send_copy()))
        self.assertIn("No space left", m.drive_state()["detail"])               # the page says why
        self.assertEqual(refuse("/token", 400, {"error": "invalid_request", "error_description": "Missing x"}), "other")
        self.assertIn("invalid_request (400) Missing x", m.drive_state()["detail"])
        self.google.refuse = {}
        self.assertIsNone(m.send_copy())
        self.assertIsNone(m.drive_state()["problem"])

    def test_unlinked_meanwhile_stays_so(self):
        self.linked()
        real = m.drive_send

        def then_off(*a):
            os.remove(m.drive_file())
            return real(*a)
        with mock.patch.object(m, "drive_send", then_off):
            m.send_copy()
        self.assertFalse(os.path.exists(m.drive_file()))

    def test_one_at_a_time(self):
        self.linked()
        with m.drive_busy:
            self.assertEqual(m.send_copy().why, "busy")
        self.assertNotIn("error", m.read_drive())

    def test_when(self):
        def at(day, hour, minute=0):
            return datetime.datetime(2026, 12, day, hour, minute)

        def due(now, **d):
            return m.drive_due({k: v.isoformat() if isinstance(v, datetime.datetime) else v
                                for k, v in dict(d, token=d.get("token", "t")).items()}, now.timestamp())
        self.assertFalse(due(at(28, 5), token=None))
        self.assertTrue(due(at(28, 5)))
        self.assertFalse(due(at(28, 3, 59), last=at(27, 4, 5)))
        self.assertTrue(due(at(28, 4), last=at(27, 4, 5)))
        self.assertTrue(due(at(28, 19), last=at(27, 4, 5)))                     # off at 4:00: once it is on
        self.assertFalse(due(at(28, 19), last=at(28, 4, 5)))
        self.assertFalse(due(at(28, 4, 30), last=at(27, 4), tried=at(28, 4), error=["other", "x"]))
        self.assertTrue(due(at(28, 5), last=at(27, 4), tried=at(28, 4), error=["other", "x"]))

    def test_the_check_tells(self):
        def check(**d):
            m.write_private(m.drive_file(), d)
            r = [r for r in m.run_checks() if r["key"] == "drive"][0]
            return r["level"], r["fr"][0]

        def hours(n):
            return (datetime.datetime.now().astimezone() - datetime.timedelta(hours=n)).isoformat(timespec="seconds")
        self.assertEqual(check()[0], "OK")
        self.assertEqual(check(token="t", since=hours(1))[0], "OK")             # just linked
        self.assertEqual(check(token="t", since=hours(99), last=hours(20), copies=3), ("OK", "Sauvegarde sur Google Drive : 3 copies"))
        self.assertEqual(check(token="t", last=hours(40))[0], "WARN")
        self.assertEqual(check(token="t", last=hours(20), error=["other", "x"])[0], "OK")
        self.assertEqual(check(token="t", last=hours(20), error=["access", "x"])[0], "WARN")
        self.assertEqual(check(token="t", last=hours(40), error=["other", "x"])[0], "WARN")


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        env = dict(os.environ, MAOS_DATA=self.data, MAOS_PORT="1", MAOS_ADMIN_PORT="2")
        return subprocess.run([sys.executable, SERVER] + list(args), env=env, capture_output=True, text=True)

    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="maos-cli-")

    def tearDown(self):
        shutil.rmtree(self.data, ignore_errors=True)

    def test_add_list_remove(self):
        r = self.run_cli("add", "salon")
        self.assertEqual(r.returncode, 0)
        key = r.stdout.strip().splitlines()[-1]
        self.assertGreater(len(key), 30)
        self.assertIn("salon", self.run_cli("list").stdout)
        self.assertNotEqual(self.run_cli("add", "salon").returncode, 0)
        self.assertEqual(self.run_cli("remove", "salon").returncode, 0)

    def test_status_json_and_check_exit_code(self):
        self.run_cli("add", "salon")
        status = json.loads(self.run_cli("status", "--json").stdout)
        self.assertEqual([c["name"] for c in status["consoles"]], ["salon"])
        self.assertEqual(self.run_cli("check").returncode, 1)               # nothing listens on ports 1 and 2

    def test_library_add_from_stdin(self):
        r = subprocess.run([sys.executable, SERVER, "library", "add", "-", "--filename", "Petit Jeu.gb"],
                           input=b"\x00" * 2048, capture_output=True,
                           env=dict(os.environ, MAOS_DATA=self.data))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(os.path.join(self.data, "library"))), ["petit-jeu.mgame"])

    def test_pair(self):
        r = self.run_cli("pair", "salon", "--url", "https://saves.example.org")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("https://saves.example.org/pair#", r.stdout)
        self.assertNotEqual(self.run_cli("pair", "Bad Name", "--url", "https://x.org").returncode, 0)

    def test_admin_link_needs_an_address(self):
        self.assertNotEqual(self.run_cli("admin-link").returncode, 0)
        r = self.run_cli("admin-link", "--url", "https://saves.example.org")
        self.assertIn("https://saves.example.org/admin/#login=", r.stdout)
        self.assertIn("on", self.run_cli("admin-web").stdout)
        self.run_cli("admin-web", "off")
        self.assertIn("off", self.run_cli("admin-web").stdout)


@unittest.skipIf(os.name == "nt", "sh")
class UpdateCommandTest(unittest.TestCase):
    """"maos-server update", as install.sh writes it, on a machine made up here."""

    def setUp(self):
        self.at = tempfile.mkdtemp(prefix="maos-update-")
        self.addCleanup(shutil.rmtree, self.at, True)
        for d in ("opt/maos-server", "etc/maos-server", "etc/systemd/system", "bin", "new/repo/server"):
            os.makedirs(os.path.join(self.at, d))
        with open(os.path.join(os.path.dirname(SERVER), "install.sh"), encoding="utf-8") as f:
            text = f.read().split("cat > /usr/local/bin/maos-server.new <<'EOF'\n")[1].split("\nEOF\n")[0]
        for d in ("/opt/", "/etc/", "/usr/local/bin/"):
            text = text.replace(d, self.at + {"/usr/local/bin/": "/bin/"}.get(d, d))
        self.write("bin/maos-server", text, True)
        self.write("etc/maos-server/source", "REPO=a/b\nREF=main\n")
        self.write("etc/systemd/system/maos-server.service", "the unit before")
        self.server(35, "opt/maos-server")
        self.write("bin/id", "#!/bin/sh\necho 0\n", True)
        self.write("bin/sleep", "#!/bin/sh\n", True)
        self.write("bin/sudo", '#!/bin/sh\n[ "$1" = -u ] && shift 2\nexec env "$@"\n', True)
        # The service answers with the version installed, unless it is broken.
        self.write("bin/systemctl", "#!/bin/sh\necho $* >> %s/systemctl\n" % self.at, True)
        self.write("bin/curl", """#!/bin/sh
at=%s
while [ $# -gt 1 ]; do [ "$1" = -o ] && out="$2"; shift; done
case "$1" in
  */api/version) f=$at/opt/maos-server/maos-server.py; grep -q broken $f && exit 7; sed -n 's/^VERSION = \\(.*\\)/{"version": \\1}/p' $f;;
  *) echo "$1" >> $at/asked; tar -czf "$out" -C $at/new repo;;
esac
""" % self.at, True)

    def write(self, file, text, run=False):
        file = os.path.join(self.at, file)
        with open(file, "w", encoding="utf-8") as f:
            f.write(text)
        if run:
            os.chmod(file, 0o755)

    def server(self, version, where, more=""):
        self.write(where + "/maos-server.py", "import sys\nVERSION = %d\n%s\nprint(open(%r).read() if 'latest' in sys.argv else 'checked')\nsys.exit('check' in sys.argv)\n"
                   % (version, more, os.path.join(self.at, "latest")))

    def update(self, latest, *args):
        self.write("latest", latest)
        self.write("new/repo/server/install.sh", "cp %s/new/repo/server/maos-server.py %s/opt/maos-server/\necho new > %s/etc/systemd/system/maos-server.service\n" % ((self.at,) * 3))
        r = subprocess.run([os.path.join(self.at, "bin/maos-server"), "update", *args], capture_output=True, text=True, timeout=30,
                           env=dict(os.environ, PATH=os.path.join(self.at, "bin") + ":" + os.environ["PATH"]))
        with open(os.path.join(self.at, "opt/maos-server/maos-server.py")) as f:
            return r.returncode, int(re.search(r"VERSION = (\d+)", f.read()).group(1)), r.stdout + r.stderr

    def test_the_version_tested_and_a_check_that_warns(self):
        self.server(36, "new/repo/server")
        code, version, said = self.update("36 server-v36")
        self.assertEqual((code, version), (0, 36), said)                 # the check's own answer (1) is not the update's
        with open(os.path.join(self.at, "asked")) as f:
            self.assertIn("/tarball/server-v36", f.read())

    def test_up_to_date(self):
        code, version, said = self.update("35 server-v35")
        self.assertEqual((code, version), (0, 35))
        self.assertIn("Up to date", said)
        self.assertFalse(os.path.exists(os.path.join(self.at, "asked")))

    def test_back_when_it_does_not_start(self):
        self.server(36, "new/repo/server", "# broken")
        code, version, said = self.update("36 server-v36")
        self.assertEqual((code, version), (1, 35), said)
        self.assertIn("back to version 35", said)
        with open(os.path.join(self.at, "etc/systemd/system/maos-server.service")) as f:
            self.assertEqual(f.read(), "the unit before")
        with open(os.path.join(self.at, "systemctl")) as f:
            self.assertIn("restart maos-server", f.read())


class PurgeTest(unittest.TestCase):
    def test_what_was_removed_long_ago(self):
        with tempfile.TemporaryDirectory() as data, mock.patch.object(m, "DATA", data):
            now = time.time()

            def day(n):
                return datetime.datetime.fromtimestamp(now - n * 86400).strftime("%Y%m%d-%H%M%S")
            old = ["library-removed/" + day(31), "consoles-removed/" + day(400), "consoles/salon/deleted/" + day(400)]
            kept = ["library-removed/" + day(5), "library-removed/notes", "consoles-removed/" + day(200), "family-saves-removed/" + day(200),
                    "consoles/salon/deleted/" + day(200), "consoles/salon/saves/" + day(900), "library", "family-saves/" + day(900)]
            for d in old + kept:
                os.makedirs(os.path.join(data, d, "x"))
            self.assertEqual(sorted(m.purge(now)), sorted(old))
            self.assertTrue(all(os.path.isdir(os.path.join(data, d, "x")) for d in kept))
            self.assertFalse(any(os.path.exists(os.path.join(data, d)) for d in old))


if __name__ == "__main__":
    unittest.main()
