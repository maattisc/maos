#!/usr/bin/env python3
"""The Kubb's shell, and a family's server beside it, for a browser
(tools/ci/dock-alone-test.mjs, or by hand):

    python3 tools/ci/dock-alone-harness.py <empty folder> <page's port> <server's port>

The server has two members, a retro game made for the test, a GameCube game and
an app. "yes <name>" on the standard input: maOS Admin says yes to the TV that
asks; "login": a link to maOS Admin; "restart": the shell starts again;
"button <event> <JSON>": a controller's (maosPad ["home"]). Prints "ready" once
both answer. Test data only."""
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

ROOT = pathlib.Path(__file__).resolve().parents[2]
if sys.argv[1] == "shell":                               # the shell itself, its controller made up
    sys.path.insert(0, str(ROOT / "dock"))
    spec = importlib.util.spec_from_file_location("maos_dock", ROOT / "dock/maos-dock.py")
    shell = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(shell)
    begin = shell.Dock.start

    def start_and_listen(self):
        begin(self)

        def listen():
            for said in sys.stdin:
                name, args = said.split(" ", 1)
                self.button(name, json.loads(args))
        threading.Thread(target=listen, daemon=True).start()
    shell.Dock.start = start_and_listen
    del sys.argv[1]
    shell.main()
    sys.exit()

work, page, port = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), int(sys.argv[3])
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
        ("horloge", {"name": "Horloge", "start": "index.html", "pad": "game", "profiles": True}, {"web/index.html":
         "<!doctype html><title>app</title><body><h1>12:00</h1><script>window.got = [];"
         "addEventListener('message', (e) => window.got.push(e.data)); parent.postMessage({ maos: 'ready' }, '*');</script>"})):
    out = io.BytesIO()
    app = "start" in info
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("app.json" if app else "game.json", json.dumps(dict(info, id=id_, format=1)))
        for n, data in files.items():
            z.writestr(n, data)
    (library / f"{id_}.{'mapp' if app else 'mgame'}").write_bytes(out.getvalue())
httpd = ThreadingHTTPServer(("127.0.0.1", port), m.PublicHandler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
(work / "home").mkdir(exist_ok=True)
env = dict(os.environ, HOME=str(work / "home"), XDG_DATA_HOME=str(work / "home/data"), XDG_CACHE_HOME=str(work / "home/cache"))


def start():
    return subprocess.Popen([sys.executable, __file__, "shell", "--page", str(page)], env=env, stdin=subprocess.PIPE, text=True)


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
        if line.startswith("button "):
            dock.stdin.write(line.split(" ", 1)[1])
            dock.stdin.flush()
            continue
        if line.strip() == "restart":
            dock.terminate()
            dock.wait(20)
            dock = start()
            continue
        if line.startswith("drop "):                 # a game the server no longer has
            (library / f"{line.split()[1]}.mgame").unlink()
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
