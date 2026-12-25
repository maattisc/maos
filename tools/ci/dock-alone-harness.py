#!/usr/bin/env python3
"""The Dock alone (no console), and a family's server beside it, for a browser
(tools/ci/dock-alone-test.mjs, or by hand):

    python3 tools/ci/dock-alone-harness.py <empty folder> <page's port> <server's port>

The server has two members, a retro game made for the test, a GameCube game and
an app. "yes <name>" on the standard input: maOS Admin says yes to the TV that
asks; "login": a link to maOS Admin; "restart": the Dock's shell starts again. Prints "ready" once both answer. Test data only."""
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer

work, page, port = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), int(sys.argv[3])
ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("maos_server", ROOT / "server/maos-server.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.DATA = str(work / "server")
m.PublicHandler.log_message = lambda *a: None
m.new_admin_link(f"http://127.0.0.1:{port}")
for name, colour in (("Lola", "pink"), ("Tom", "green")):
    m.add_member(name, colour)
nes = work / "test.nes"
subprocess.run([sys.executable, str(ROOT / "tools/ci/make-test-nes.py"), str(nes)], check=True)
library = pathlib.Path(m.library_dir())
library.mkdir(parents=True, exist_ok=True)
for id_, info, files in (
        ("essai", {"name": "Essai", "platform": "nes", "rom": "essai.nes"}, {"essai.nes": nes.read_bytes()}),
        ("disque", {"name": "Disque", "platform": "gc", "rom": "disque.rvz"}, {"disque.rvz": b"disc"}),
        ("horloge", {"name": "Horloge", "start": "index.html"}, {"web/index.html": "<h1>12:00</h1>"})):
    out = io.BytesIO()
    app = "start" in info
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("app.json" if app else "game.json", json.dumps(dict(info, id=id_, format=1)))
        for n, data in files.items():
            z.writestr(n, data)
    (library / f"{id_}.{'mapp' if app else 'mgame'}").write_bytes(out.getvalue())
httpd = ThreadingHTTPServer(("127.0.0.1", port), m.PublicHandler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
(work / "link.key").write_text("a3" * 32)
(work / "home").mkdir(exist_ok=True)
env = dict(os.environ, HOME=str(work / "home"), XDG_DATA_HOME=str(work / "home/data"), XDG_CACHE_HOME=str(work / "home/cache"))


def start():
    return subprocess.Popen([sys.executable, str(ROOT / "dock/maos-dock.py"), "--key-file", str(work / "link.key"),
                             "--link", f"127.0.0.1:{port + 1}", "--page", str(page)], env=env)


dock = start()
for _ in range(100):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{page}/state").close()
        break
    except OSError:
        time.sleep(0.1)
print("ready", flush=True)
try:
    for line in sys.stdin:
        if line.strip() == "restart":
            dock.terminate()
            dock.wait(20)
            dock = start()
            continue
        if line.strip() == "login":
            print(m.new_admin_link(f"http://127.0.0.1:{port}"), flush=True)
            continue
        for lid in list(m.links):
            if not m.links[lid]["name"]:
                m.accept_link(lid, line.split()[1])
                print("accepted", flush=True)
finally:
    dock.terminate()
    dock.wait(5)
