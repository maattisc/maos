#!/usr/bin/env python3
"""maOS on the Dock: the Dock's shell (docs/DOCKED.md). Python 3, standard
library only, like the server.

  python3 dock/maos-dock.py --key-file ~/dock/link.key [--link 0.0.0.0:8472] [--page 8480]

The console comes to the Dock over the direct link (docs/DOCK.md): it
connects to --link, both prove they hold the key shared at pairing, and the
console gives the Dock its interface. The Dock's kiosk (Chromium) shows that
interface from http://127.0.0.1:<page>/, where this shell offers it the same
bridge as the console's Android shell (docs/BRIDGE.md, read here as
dock/bridge.json):

- the console's methods are asked of the console, the same way for all;
- the screen's are answered here;
- the hand's (Miracast, brightness, power...) get a still answer;
- the console's events (and the controller's) are passed to the page.

The Dock keeps nothing of the family: the interface, the console's storage
and its files (covers, pictures) stay in memory, and are gone when the
console leaves. It never talks to the server.

The link: one JSON object per line, both ways.
  Dock:    {"t": "hello", "v": 1, "nonce": n1, "shell": "0.3.0"}
  console: {"t": "hello", "v": 1, "nonce": n2, "proof": HMAC(key, "console n1 n2")}
  Dock:    {"t": "ok", "proof": HMAC(key, "dock n1 n2")}   (or "refused", with "why")
  console: {"t": "ui", "version": "...", "zip": base64}      its interface
  Dock:    {"t": "call", "id": i, "method": m, "args": [...]} -> {"t": "answer", "id": i, "value": v}
  Dock:    {"t": "file", "id": i, "path": "art/x.png"}       -> {"t": "answer", "id": i, "data": base64 or null, "type": mime}
  Dock:    {"t": "pad", "mode": "" | "menu" | "game"}        which buttons the console sends
  console: {"t": "event", "name": "maosPad", "args": ["up"]}

The console updates the Dock (docs/DOCKED.md, "The Dock updated by the
console"): when its own copy of this shell is newer, its hello says
"update": true and, once both have proved the key (whatever the link's
version), instead of the interface:
  console: {"t": "shell", "version": "...", "zip": base64, "sha256": hex}
  Dock:    {"t": "updated"} (or "refused"); this shell then starts again,
           new (its service: Restart=always), and the console comes back.
This part never changes, so that any Dock can be brought up to date.
"""
import argparse
import base64
import hashlib
import hmac
import io
import json
import mimetypes
import os
import pathlib
import queue
import re
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = pathlib.Path(__file__).resolve().parent
VERSION = "0.3.0"          # this shell, shown next to the interface's version
RESTART = 3                # the exit code after an update: the service starts it again
# What an update may hold: this folder's own files, nothing else.
SHELL_FILE = re.compile(r"^[a-z0-9][a-z0-9.-]*\.(py|js|json|service)$")
LINK_VERSION = 1           # the link's messages; the console says the same or is refused
CALL_S = 3                 # a call the console does not answer in time gets null
MAX_LINE = 64 << 20        # the interface comes in one line
BRIDGE = json.loads((HERE / "bridge.json").read_text(encoding="utf-8"))

# The hand's methods: what the console says when it has none of it.
HAND = {
    "setBrightness": None,
    "getSystemBrightness": 1.0,
    "getCastDisplay": "",
    "openCast": False,
    "castScan": False,
    "castConnect": False,
    "stopCast": False,
    "power": False,
    "powerOptions": json.dumps({"screen": False, "reboot": False, "off": False}),
    "pauseKiosk": None,
    "resumeKiosk": None,
    "isDocked": False,
    "leaveDock": None,
}


def proof(key, who, n1, n2):
    return hmac.new(key, f"{who} {n1} {n2}".encode(), hashlib.sha256).hexdigest()


class Console:
    """The console on the link, once it proved it holds the key."""

    def __init__(self, dock, sock, reader):
        self.dock, self.sock, self.reader = dock, sock, reader
        self.lock = threading.Lock()
        self.waiting = {}            # id -> [threading.Event, answer]
        self.next = 0
        self.open = True

    def send(self, msg):
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        with self.lock:
            self.sock.sendall(data)

    def ask(self, msg, timeout=CALL_S):
        """Sends a call or a file request and waits for its answer (None after timeout)."""
        with self.lock:
            self.next += 1
            i = self.next
            slot = self.waiting[i] = [threading.Event(), None]
        msg["id"] = i
        try:
            self.send(msg)
        except OSError:
            self.waiting.pop(i, None)
            return None
        slot[0].wait(timeout)
        self.waiting.pop(i, None)
        return slot[1]

    def call(self, method, args):
        answer = self.ask({"t": "call", "method": method, "args": args})
        return None if answer is None else answer.get("value")

    def file(self, path):
        answer = self.ask({"t": "file", "path": path}, timeout=10)
        if not answer or answer.get("data") is None:
            return None
        return answer.get("type") or "application/octet-stream", base64.b64decode(answer["data"])

    def run(self):
        """Reads the console's messages until it leaves."""
        try:
            for line in self.reader:
                msg = json.loads(line)
                t = msg.get("t")
                if t == "answer":
                    slot = self.waiting.get(msg.get("id"))
                    if slot:
                        slot[1] = msg
                        slot[0].set()
                elif t == "event":
                    self.dock.console_event(msg.get("name", ""), msg.get("args") or [])
                elif t == "ui":
                    self.dock.take_ui(msg.get("version", ""), base64.b64decode(msg.get("zip", "")))
        except (OSError, ValueError) as e:
            print(f"link: {e}", flush=True)
        finally:
            self.open = False
            for slot in list(self.waiting.values()):
                slot[0].set()
            try:
                self.sock.close()
            except OSError:
                pass
            self.dock.console_gone(self)


class Dock:
    def __init__(self, key):
        self.key = key
        self.page_key = secrets.token_hex(16)    # the maOS page's only (window.maosKey)
        self.console = None
        self.ui_dir = None                       # the console's interface, unpacked
        self.ui_tmp = None                       # the folder that holds it
        self.ui_version = ""
        self.files = {}                          # the console's files asked by the page
        self.pages = []                          # one queue per open page (its events)
        self.volume = 50
        self.lock = threading.Lock()

    # ---------------------------------------------------------- The link ----
    def serve_link(self, host, port):
        srv = socket.create_server((host, port), reuse_port=False)
        print(f"link: waiting for the console on {host}:{port}", flush=True)
        while True:
            sock, peer = srv.accept()
            threading.Thread(target=self.meet, args=(sock, peer), daemon=True).start()

    def meet(self, sock, peer):
        """Both sides prove they hold the key; then the console is the one."""
        try:
            sock.settimeout(5)
            reader = sock.makefile("rb")
            n1 = secrets.token_hex(16)
            sock.sendall((json.dumps({"t": "hello", "v": LINK_VERSION, "nonce": n1, "shell": VERSION}) + "\n").encode())
            hello = json.loads(reader.readline(MAX_LINE))
            n2 = str(hello.get("nonce", ""))
            if hello.get("t") != "hello" or not n2:
                raise ValueError("no hello")
            if not hmac.compare_digest(str(hello.get("proof", "")), proof(self.key, "console", n1, n2)):
                raise ValueError("wrong key")
            if hello.get("update") is True:
                return self.update(sock, reader, proof(self.key, "dock", n1, n2), peer)
            if hello.get("v") != LINK_VERSION:
                sock.sendall((json.dumps({"t": "refused", "why": "version", "dock": LINK_VERSION}) + "\n").encode())
                raise ValueError(f"link version {hello.get('v')}, this Dock speaks {LINK_VERSION}")
            sock.sendall((json.dumps({"t": "ok", "proof": proof(self.key, "dock", n1, n2)}) + "\n").encode())
            sock.settimeout(None)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except (OSError, ValueError) as e:
            print(f"link: {peer[0]} refused ({e})", flush=True)
            sock.close()
            return
        console = Console(self, sock, reader)
        with self.lock:
            old, self.console = self.console, console
        if old:
            old.sock.close()
        print(f"link: the console is here ({peer[0]})", flush=True)
        console.run()

    def update(self, sock, reader, mine, peer):
        """The console brings a newer shell: its files replace these, then a new start."""
        sock.settimeout(30)
        sock.sendall((json.dumps({"t": "ok", "proof": mine}) + "\n").encode())
        msg = json.loads(reader.readline(MAX_LINE))
        try:
            if msg.get("t") != "shell":
                raise ValueError("no shell")
            data = base64.b64decode(msg.get("zip", ""))
            if hashlib.sha256(data).hexdigest() != msg.get("sha256"):
                raise ValueError("damaged on the way")
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                names = z.namelist()
                if "maos-dock.py" not in names or not all(SHELL_FILE.match(n) for n in names):
                    raise ValueError("not a Dock's shell")
                files = {n: z.read(n) for n in names}
            compile(files["maos-dock.py"], "maos-dock.py", "exec")   # never a broken one
            for name, body in files.items():               # one file at a time, each whole
                tmp = HERE / (name + ".new")
                tmp.write_bytes(body)
                os.replace(tmp, HERE / name)
        except (OSError, ValueError, SyntaxError, zipfile.BadZipFile) as e:
            sock.sendall((json.dumps({"t": "refused", "why": str(e)}) + "\n").encode())
            sock.close()
            print(f"update: refused ({e})", flush=True)
            return
        sock.sendall((json.dumps({"t": "updated"}) + "\n").encode())
        sock.close()
        print(f"update: shell {msg.get('version')} from the console ({peer[0]}), starting again", flush=True)
        os._exit(RESTART)

    def take_ui(self, version, data):
        """The console's interface: unpacked in memory's place (a temporary folder)."""
        d = pathlib.Path(tempfile.mkdtemp(prefix="maos-ui-", dir=os.environ.get("XDG_RUNTIME_DIR")))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                target = (d / name).resolve()
                if d.resolve() not in target.parents and target != d.resolve():
                    raise ValueError(f"bad path in the interface: {name}")
            z.extractall(d)
        root = d / "ui" if (d / "ui" / "index.html").is_file() else d
        with self.lock:
            old, self.ui_tmp, self.ui_dir, self.ui_version = self.ui_tmp, d, root, version
            self.files = {}
        if old:
            shutil.rmtree(old, ignore_errors=True)
        print(f"interface {version} from the console", flush=True)
        self.to_pages("__reload", [])

    def console_gone(self, console):
        with self.lock:
            if self.console is not console:
                return
            self.console, old, self.ui_tmp, self.ui_dir, self.files = None, self.ui_tmp, None, None, {}
        if old:
            shutil.rmtree(old, ignore_errors=True)
        print("link: the console left", flush=True)
        self.to_pages("__reload", [])

    def console_event(self, name, args):
        # Only the console's own events and its controller's; never its screen's.
        if BRIDGE["events"].get(name) in ("console", "buttons"):
            self.to_pages(name, args)

    # ---------------------------------------------------------- The page ----
    def to_pages(self, name, args):
        for q in list(self.pages):
            q.put({"name": name, "args": args})

    def bridge(self, method, args):
        """One bridge call from the page, already checked (its key)."""
        info = BRIDGE["methods"].get(method)
        if info is None:
            raise KeyError(method)
        here = getattr(self, "screen_" + method, None)
        if here is not None:
            return here(*(args[1:] if info["key"] else args))
        if info["kind"] == "hand":
            return HAND.get(method)
        if info["kind"] == "console":
            console = self.console
            if console is None:
                return None
            # The console puts its own key in place of the page's.
            return console.call(method, [""] + list(args[1:]) if info["key"] else list(args))
        return None

    # The screen's methods (docs/BRIDGE.md, kind "screen").
    def screen_getPlace(self):
        return "dock"

    def screen_getShellVersion(self):
        return "Dock " + VERSION

    def screen_ready(self):
        return None

    def screen_restartUi(self):
        self.to_pages("__reload", [])

    def screen_getVolume(self):
        return self.volume

    def screen_setVolume(self, percent):
        self.volume = max(0, min(100, int(percent)))
        try:   # the TV's sound by HDMI, when the Dock has ALSA's mixer
            import subprocess
            subprocess.run(["amixer", "-q", "sset", "PCM", f"{self.volume}%"], timeout=3, check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, ValueError):
            pass
        self.to_pages("maosVolumeEvent", [self.volume])
        return True

    def screen_setAppOpen(self, is_open):
        return None

    def screen_setAppPad(self, mode):
        console = self.console
        if console:
            try:
                console.send({"t": "pad", "mode": mode or ""})
            except OSError:
                pass

    def screen_launchGame(self, core, rom, profile):
        return "no-rom"        # games on the Dock: docs/DOCKED.md, step 5

    def screen_playGame(self, core, rom, profile, name):
        return "no-rom"


WAITING = """<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>maOS</title>
<style>html{height:100%;background:#F4F5F8;color:#1c2030;font:500 40px system-ui,sans-serif}
body{height:100%;margin:0;display:flex;align-items:center;justify-content:center}</style>
<body><p>Allumez la console près du Dock</p>
<script>setInterval(function(){fetch('/state').then(function(r){return r.json()})
.then(function(s){if(s.console)location.reload()}).catch(function(){})},2000)</script>"""


def handler(dock, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, body, ctype="text/plain; charset=utf-8", extra=()):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def mine(self):
            # Only the kiosk on this machine, by this shell's own name (no other
            # name pointed at 127.0.0.1 reaches the bridge).
            if self.headers.get("Host") not in hosts:
                self.reply(403, b"no")
                return False
            return True

        def do_POST(self):
            if not self.mine():
                return
            if self.path != "/bridge":
                return self.reply(404, b"")
            try:
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(min(n, 1 << 20)))
                if not hmac.compare_digest(str(req.get("key", "")), dock.page_key):
                    return self.reply(403, b"{}", "application/json")
                value = dock.bridge(str(req.get("method", "")), list(req.get("args") or []))
                out = json.dumps({"value": value}).encode()
            except KeyError as e:
                out = json.dumps({"error": f"unknown method {e}"}).encode()
            except (ValueError, TypeError) as e:
                out = json.dumps({"error": str(e)}).encode()
            self.reply(200, out, "application/json")

        def do_GET(self):
            if not self.mine():
                return
            path = self.path.split("?", 1)[0]
            if path == "/state":
                return self.reply(200, json.dumps({"console": dock.ui_dir is not None}).encode(), "application/json")
            if path == "/dock/bridge.js":
                return self.reply(200, (HERE / "bridge.js").read_bytes(), "text/javascript; charset=utf-8")
            if path == "/dock/bridge.json":
                return self.reply(200, (HERE / "bridge.json").read_bytes(), "application/json")
            if path == "/events":
                return self.events()
            if path.startswith("/files/"):
                return self.console_file(path[len("/files/"):])
            ui = dock.ui_dir
            if ui is None:
                return self.reply(200, WAITING.encode(), "text/html; charset=utf-8")
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            f = (ui / rel).resolve()
            if ui.resolve() not in f.parents or not f.is_file():
                return self.reply(404, b"")
            body = f.read_bytes()
            if rel == "index.html":
                # The bridge before the interface's own scripts, with the page's key.
                shim = ('<script>window.maosKey = %s;</script><script src="/dock/bridge.js"></script>'
                        % json.dumps(dock.page_key)).encode()
                body = body.replace(b"<head>", b"<head>" + shim, 1)
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript"):
                ctype += "; charset=utf-8"
            self.reply(200, body, ctype)

        def console_file(self, rel):
            console = dock.console
            if console is None or ".." in rel.split("/"):
                return self.reply(404, b"")
            got = dock.files.get(rel)
            if got is None:
                got = console.file(rel)
                if got is None:
                    return self.reply(404, b"")
                dock.files[rel] = got
            self.reply(200, got[1], got[0])

        def events(self):
            q = queue.Queue()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            dock.pages.append(q)
            try:
                while True:
                    try:
                        msg = q.get(timeout=15)
                        self.wfile.write(b"data: " + json.dumps(msg).encode() + b"\n\n")
                    except queue.Empty:
                        self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                dock.pages.remove(q)

    return Page


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--key-file", required=True, help="the key shared with the console at pairing (hex)")
    ap.add_argument("--link", default="0.0.0.0:8472", help="where the console comes (host:port)")
    ap.add_argument("--page", type=int, default=8480, help="the kiosk's port, on 127.0.0.1 only")
    a = ap.parse_args()
    key = bytes.fromhex(pathlib.Path(a.key_file).read_text().strip())
    if len(key) < 16:
        sys.exit("the key must be 16 bytes at least")
    dock = Dock(key)
    host, port = a.link.rsplit(":", 1)
    threading.Thread(target=dock.serve_link, args=(host, int(port)), daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", a.page), handler(dock, a.page))
    srv.daemon_threads = True
    print(f"page: http://127.0.0.1:{a.page}/", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
