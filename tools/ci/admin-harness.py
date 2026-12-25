#!/usr/bin/env python3
"""A maOS server for maOS Admin's browser test (tools/ci/admin-steady.mjs).

    python3 tools/ci/admin-harness.py <data dir> <port>

Two consoles (one never seen), two games, a pack with codes, the family
(two members, a photo, an avatar unlocked), an update available; no network (GitHub and the games database are never asked).
Prints the one-time login link, then serves until killed.
"""
import importlib.util
import io
import json
import os
import sys
import time
import zipfile
from http.server import ThreadingHTTPServer

data, port = sys.argv[1], int(sys.argv[2])
os.environ["MAOS_DATABASE"] = "file:///nonexistent"
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("maos_server", os.path.join(here, "..", "..", "server", "maos-server.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

m.DATA = data
m.latest_cache.update(at=time.time() + 10 ** 9, version=m.VERSION + 1)
m.UPDATE_UNIT = os.path.join(data, "unit")
open(m.UPDATE_UNIT, "w").close()
os.makedirs(m.library_dir(), exist_ok=True)
for pid, name in (("tetris", "Tetris"), ("zelda", "The Legend of Zelda")):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("game.json", json.dumps({"id": pid, "name": name, "rom": pid + ".gb", "platform": "gb", "year": "1989"}))
        z.writestr(pid + ".gb", b"x")
    with open(os.path.join(m.library_dir(), pid + ".mgame"), "wb") as f:
        f.write(b.getvalue())
m.add_console("salon")
m.add_console("chambre")
m.write_atomic(os.path.join(m.console_dir("salon"), "saves", "leo", "zelda.srm"), b"x")
m.note_seen("salon", upload=True)
m.create_pack("noel", "La surprise de Noël", ["tetris.mgame"], m.make_code())
m.add_code("noel", m.make_code())
mattis = m.add_member("Mattis", "blue")["id"]
lea = m.add_member("Léa", "pink")["id"]
m.save_avatar(mattis, m.maos_icon(64, False))
m.update_member(mattis, {"avatar": mattis})
m.save_avatar("heros", m.maos_icon(64, True))
m.add_unlock(lea, "avatar", "heros", "admin")
m.write_atomic(os.path.join(m.console_dir("salon"), "profiles.json"),
               json.dumps([{"id": "leo", "name": "Léo", "color": "pink", "member": lea}]).encode("utf-8"))

# Léa's games: one with a past version, one that two consoles moved on.
def family_save(file, console, base, data):
    return m.put_family_save(m.family_save_dir(lea, "gb", file), console, base, 1764590000000, data)["version"]


family_save("tetris.srm", "salon", family_save("tetris.srm", "salon", None, b"1"), b"2")
first = family_save("zelda.srm", "salon", None, b"1")
family_save("zelda.srm", "salon", first, b"2")
family_save("zelda.srm", "chambre", first, b"3")
m.keep_version(os.path.join(m.console_dir("salon"), "versions", "profiles.json"),
               json.dumps([{"id": "tom", "name": "Tom", "color": "blue"}]).encode("utf-8"))

m.PublicHandler.log_message = lambda *a: None       # quiet: the test prints its own lines
server = ThreadingHTTPServer(("127.0.0.1", port), m.PublicHandler)
print(m.new_admin_link("http://127.0.0.1:%d" % port), flush=True)
server.serve_forever()
