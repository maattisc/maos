"""maOS on the Kubb: its updates, from GitHub's releases: the interface ("v<version>") and this shell ("dock-v<version>").

A new one is on trial: it replaces the old one, which is kept beside it, and
comes back if the new one does not start.
 - The interface: its page says it started (ready) within TRIAL_S of being
   shown, else the previous one is back.
 - This shell: tools/dock/keep.sh, which never changes with it, counts its
   starts before each one. At the third without a word (started(), below) the
   previous one is back.
A version that failed is never taken again; a newer one is."""
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import threading
import time
import zipfile

import server
from saves import write

REPO = "maattisc/maos"
API = "https://api.github.com/repos/" + REPO + "/releases?per_page=100&page="
HERE = pathlib.Path(__file__).resolve().parent
TRIAL_S = 40
EVERY_S = 6 * 3600
LOOK_S = 60
RETRY_S = 1800                # without an answer: awake again before the network, often
KINDS = {"ui": ("v", "maos-ui-"), "dock": ("dock-v", "maos-dock-")}
VERSION = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,5}")


def number(v):
    return tuple(map(int, v.split("."))) if VERSION.fullmatch(v or "") else (0, 0, 0)


def unzip(data, to):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.startswith("/") or "\\" in name or ".." in name.split("/"):
                raise ValueError("bad path in the archive")
        z.extractall(to)


def swap(new, now, before):
    """new takes now's place, which becomes before; put back if it fails."""
    shutil.rmtree(before, ignore_errors=True)
    if now.exists():
        os.replace(now, before)
    try:
        os.replace(new, now)
    except OSError:
        if before.exists():
            os.replace(before, now)
        raise


class Updates:
    def __init__(self, home, version, tell, busy, restart, reload):
        """busy(): a game or an app is open; restart(): this shell, again; reload(): the page."""
        self.home, self.version, self.tell, self.busy = home, version, tell, busy
        self.restart, self.reload = restart, reload
        self.ui = home / "ui"
        self.status = {"state": "idle"}
        self.running = threading.Lock()
        self.timer = None
        self.lock = threading.Lock()

    # ------------------------------------------------------------ What is here ----
    def ui_dir(self):
        """The interface to show: the one installed, else the one that came with this shell."""
        for d in (self.ui, HERE.parent / "ui"):
            if (d / "index.html").is_file():
                return d
        return None

    def ui_version(self):
        try:
            return json.loads((self.ui_dir() / "version.json").read_text(encoding="utf-8-sig"))["version"]
        except (TypeError, OSError, ValueError, KeyError):
            return "0.0.0"

    def broken(self, kind):
        f = HERE.parent / "dock-broken" if kind == "dock" else self.home / "ui-broken"
        try:
            return f.read_text().strip()
        except OSError:
            return ""

    # ----------------------------------------------------------------- Trials ----
    def shown(self):
        """The interface's page was asked for: if it is new, it has TRIAL_S to say it started."""
        with self.lock:
            if self.timer or not (self.ui / ".trial").exists():
                return
            self.timer = threading.Timer(TRIAL_S, self.back)
            self.timer.daemon = True
            self.timer.start()

    def ready(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            (self.ui / ".trial").unlink(missing_ok=True)

    def back(self):
        with self.lock:
            self.timer = None
            if not (self.ui / ".trial").exists():
                return
            bad = self.ui_version()
            write(self.home / "ui-broken", bad.encode())
            shutil.rmtree(self.ui)
            if (self.home / "ui-before").is_dir():
                os.replace(self.home / "ui-before", self.ui)
        print(f"update: the interface {bad} did not start, back to {self.ui_version()}", flush=True)
        self.say("rolled-back", self.ui_version(), bad)
        self.reload()

    def started(self):
        """This shell runs, and answers: it is kept."""
        (HERE.parent / "dock-trial").unlink(missing_ok=True)

    # ------------------------------------------------------------------ Check ----
    def say(self, state, version=None, message=None):
        self.status = {k: v for k, v in (("state", state), ("version", version), ("message", message)) if v}
        self.tell("maosUpdateEvent", self.status)

    def start(self):
        def loop():
            last = 0
            while True:
                time.sleep(LOOK_S)               # the time asleep is not in it: the clock tells it
                if abs(time.time() - last) < EVERY_S:
                    continue
                last = time.time()
                try:
                    self._check()
                except Exception as e:           # whatever it was, the next one takes place
                    print(f"update: {e!r}", flush=True)
                if self.status.get("state") == "error":
                    last -= EVERY_S - RETRY_S
        threading.Thread(target=loop, daemon=True).start()

    def check(self):
        threading.Thread(target=self._check, daemon=True).start()

    def releases(self):
        out = []
        for page in range(1, 6):
            with server.ask(API + str(page), headers={"Accept": "application/vnd.github+json"}, timeout=20) as r:
                part = json.loads(r.read())
            out += part
            if len(part) < 100:
                break
        return out

    def newest(self, releases, kind, have):
        """(version, asset) of the newest release after have; None."""
        tag, name = KINDS[kind]
        best = None
        for r in releases:
            v = r.get("tag_name", "").removeprefix(tag) if r.get("tag_name", "").startswith(tag) else ""
            if r.get("draft") or r.get("prerelease") or number(v) <= number(have) or number(v) <= number(self.broken(kind)):
                continue
            asset = next((a for a in r.get("assets", []) if a["name"] == f"{name}{v}.zip"), None)
            if asset and (best is None or number(v) > number(best[0])):
                best = (v, asset)
        return best

    def download(self, asset):
        with server.ask(asset["browser_download_url"]) as r:
            data = r.read(64 << 20)
        if asset.get("digest") != "sha256:" + hashlib.sha256(data).hexdigest():
            raise ValueError("not the file announced")
        return data

    def _check(self):
        if not self.running.acquire(blocking=False):
            return
        try:
            self.say("checking")
            releases = self.releases()
            ui = self.newest(releases, "ui", self.ui_version())
            shell = self.newest(releases, "dock", self.version)
            if ui:
                self.say("downloading", ui[0])
                self.put_ui(self.download(ui[1]))
            if shell:
                self.say("downloading", shell[0], "système")
                new = self.prepare_shell(shell[0], self.download(shell[1]))
                if self.busy():                          # its restart waits for nothing to be in use
                    self.say("waiting", shell[0], "système")
                    while self.busy():
                        time.sleep(5)
                self.say("installing", shell[0], "système")
                self.put_shell(new)
                return
            self.say("ready" if ui else "up-to-date", self.ui_version())
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, SyntaxError) as e:
            print(f"update: {e}", flush=True)
            self.say("error", message="GitHub ne répond pas" if isinstance(e, OSError) else "mise à jour abîmée")
        finally:
            self.running.release()

    def put_ui(self, data):
        new = self.home / "ui-new"
        shutil.rmtree(new, ignore_errors=True)
        unzip(data, new)
        if not (new / "index.html").is_file() or not (new / "version.json").is_file():
            raise ValueError("not an interface")
        (new / ".trial").touch()
        with self.lock:
            if self.timer:                               # the one before was still on trial
                self.timer.cancel()
                self.timer = None
            swap(new, self.ui, self.home / "ui-before")

    def prepare_shell(self, version, data):
        new = HERE.parent / "dock-new"
        shutil.rmtree(new, ignore_errors=True)
        unzip(data, new)
        text = (new / "maos-dock.py").read_text(encoding="utf-8")
        if f'\nVERSION = "{version}"' not in text:
            raise ValueError("not this shell")
        for f in new.glob("*.py"):                       # never one that cannot be read
            compile(f.read_text(encoding="utf-8"), f.name, "exec")
        return new

    def put_shell(self, new):
        if not (HERE.parent / "keep-shell").exists():    # nobody to bring the old one back: not replaced
            raise ValueError("this console has no keep.sh")
        write(HERE.parent / "dock-trial", b"0")
        swap(new, HERE, HERE.parent / "dock-before")
        print("update: a new shell, starting again", flush=True)
        self.restart()
