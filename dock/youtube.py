"""maOS on the Kubb: YouTube without ads (docs/KUBB.md, "YouTube").

VacuumTube shows YouTube's own page for televisions and leaves its ads out. A
program with its window, over maOS's page, like the games; it reads the
controllers itself, lent meanwhile. Home closes it: YouTube knows where a video
was left. It keeps its account in its own folder."""
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import tarfile
import tempfile
import threading

import saves
import server

VERSION = "2.1.1"
URL = f"https://github.com/shy1132/VacuumTube/releases/download/v{VERSION}/VacuumTube-x64.tar.gz"
SHA256 = "b1eb32589e33641defa39b06faaa908cc7b2f87ac149b8f343e4857dadd5dae4"
CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "maos-dock"
USER = pathlib.Path.home() / ".local/share/maos-youtube"         # its own folder: settings, the account
# No update by itself, and nothing on the home network may drive it.
SETTINGS = {"adblock": True, "fullscreen": True, "controller_support": True, "hardware_decoding": True,
            "auto_update": False, "device_discoverability": False}


def program():
    """Where it is: its published release, downloaded and unpacked once."""
    place = CACHE / f"youtube-{VERSION}"
    if (place / "vacuumtube").is_file():
        return place
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        f, sha = pathlib.Path(tmp) / "youtube.tar.gz", hashlib.sha256()
        with server.ask(URL) as r, open(f, "wb") as out:
            while part := r.read(1 << 20):
                sha.update(part)
                out.write(part)
        if sha.hexdigest() != SHA256:
            raise OSError("VacuumTube is not the pinned one")
        with tarfile.open(f) as t:
            t.extractall(pathlib.Path(tmp) / "all", filter="data")
        new = next(pathlib.Path(tmp).glob("all/**/vacuumtube"), None)
        if new is None:
            raise OSError("VacuumTube is not in its archive")
        for old in CACHE.glob("youtube-*"):
            shutil.rmtree(old, ignore_errors=True)
        os.replace(new.parent, place)
    return place


def settings():
    """Ours over its own, which it keeps in the same file."""
    f = USER / "config.json"
    try:
        all_ = dict(json.loads(f.read_text()))
    except (OSError, ValueError, TypeError):
        all_ = {}
    saves.write(f, json.dumps({**all_, **SETTINGS}).encode())


class YouTube:
    """On the TV as a game is (maos-dock.py, Dock.game), without a save nor a pause."""
    frame = last = None

    def __init__(self, dock):
        self.dock = dock
        self.proc = None
        self.state = "loading"
        self.done = self.stopping = False

    def tell(self, state, **more):
        print(f"youtube: {state}", flush=True)
        self.state = state
        self.last = json.dumps(dict(state=state, name="YouTube", program=True, **more))
        self.dock.to_pages("maosDockGame", [self.last])

    def playing(self):
        return self.state == "playing"

    def run(self):
        try:
            self.tell("loading")
            place = program()
            settings()
            if self.stopping:
                return self.tell("ended")
            self.dock.pads.lend(True)
            # Without the session's bus it would not leave the service's group: it ends with maOS's shell.
            env = dict(os.environ, LANG="fr_FR.UTF-8", DBUS_SESSION_BUS_ADDRESS="disabled:")
            self.proc = subprocess.Popen([place / "vacuumtube", f"--portable={USER}", "--fullscreen", "--ozone-platform=wayland"],
                                         env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.tell("playing")
            if self.proc.wait() == 0 or self.stopping:
                self.tell("ended")
            else:
                self.tell("ended", error="YouTube s'est arrêté")
        except (OSError, tarfile.TarError) as e:
            print(f"youtube: {e}", flush=True)
            self.tell("ended", error="YouTube ne peut pas démarrer")
        finally:
            self.done = True
            self.dock.pads.lend(False)

    def pause(self):
        """Home, or the Kubb going to sleep."""
        self.stop()

    def stop(self):
        self.stopping = True
        threading.Thread(target=self.end, daemon=True).start()

    def end(self):
        for how in (signal.SIGTERM, signal.SIGKILL):
            if self.proc is None or self.proc.poll() is not None:
                return
            self.proc.send_signal(how)
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                continue

    def menu(self, _):
        return False

    # It reads the controllers itself.
    def pad(self, *_):
        pass

    def axes(self, *_):
        pass
