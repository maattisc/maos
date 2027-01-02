"""maOS on the Kubb: Steam (docs/KUBB.md, "Steam").

Its own full-screen interface, over maOS's page, like the games; it reads the
controllers itself, lent meanwhile. Installed once by tools/dock/install-steam.sh;
all it has (its account, its games) is in its own folder."""
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time

import saves
import xwindow

STEAM = pathlib.Path("/usr/games/steam")
USER = pathlib.Path.home() / ".local/share/maos-steam"           # its home: the account, the games, their saves
CLOSE_S = 9                                                      # the time it has to end by itself


def settings():
    """In French: it takes the system's language for English."""
    f = USER / ".steam/registry.vdf"
    try:
        was = f.read_text()
    except (OSError, ValueError):
        return                            # its first start writes it
    now = re.sub(r'("language"\s*)"english"', r'\1"french"', was)
    if now != was:
        saves.write(f, now.encode())


def in_game(proc=pathlib.Path("/proc")):
    """A game started by Steam goes on."""
    for f in proc.glob("[0-9]*/cmdline"):
        try:
            if b"SteamLaunch\0AppId=" in f.read_bytes():
                return True
        except OSError:
            pass                          # ended meanwhile
    return False


class Steam:
    """On the TV as a game is (maos-dock.py, Dock.game), without a save nor a pause."""
    frame = last = None

    def __init__(self, dock):
        self.dock = dock
        self.proc = self.env = None
        self.state = "loading"
        self.done = self.stopping = False

    def tell(self, state, **more):
        print(f"steam: {state}", flush=True)
        self.state = state
        self.last = json.dumps(dict(state=state, name="Steam", program=True, **more))
        self.dock.to_pages("maosDockGame", [self.last])

    def playing(self):
        return self.state == "playing"

    def run(self):
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="maos-steam-", dir=os.environ.get("XDG_RUNTIME_DIR")))
        try:
            self.tell("loading")
            if not STEAM.is_file():
                raise OSError("Steam is not here (tools/dock/install-steam.sh)")
            USER.mkdir(parents=True, exist_ok=True)
            settings()
            # Debian's script asks with a window, which no controller answers, whether to install Steam: yes.
            (tmp / "zenity").write_text("#!/bin/sh\nexit 0\n")
            (tmp / "zenity").chmod(0o700)
            self.env = dict(os.environ, HOME=str(USER), LANG="fr_FR.UTF-8", DISPLAY=os.environ.get("DISPLAY", ":0"),
                            PATH=f"{tmp}:{os.environ.get('PATH', '/usr/bin:/bin')}")
            if self.stopping:
                return self.tell("ended")
            self.dock.pads.lend(True)
            # A group of its own, to end all of it.
            self.proc = self.start("-gamepadui", start_new_session=True)
            self.appear()
            if self.proc.poll() is None:
                self.tell("playing")
            if self.proc.wait() == 0 or self.stopping:
                self.tell("ended")
            else:
                self.tell("ended", error="Steam s'est arrêté")
        except OSError as e:
            print(f"steam: {e}", flush=True)
            self.tell("ended", error="Steam ne peut pas démarrer")
        finally:
            self.done = True
            self.dock.pads.lend(False)
            shutil.rmtree(tmp, ignore_errors=True)

    def start(self, what, **more):
        return subprocess.Popen([STEAM, what], env=self.env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)

    def appear(self):
        """Until its window is there: a few seconds, more when it brings itself up to date."""
        try:
            windows = xwindow.Windows(None, self.env["DISPLAY"])
        except (OSError, AttributeError):
            return
        try:
            while self.proc.poll() is None and not self.stopping and not windows.shown():
                time.sleep(.2)
        finally:
            windows.close()

    def pause(self):
        """Home, or the Kubb going to sleep. In a game, Home is Steam's own menu: closing it would lose the game."""
        if not in_game():
            self.stop()

    def stop(self):
        if not self.stopping:
            self.stopping = True
            threading.Thread(target=self.end, daemon=True).start()

    def end(self):
        if self.proc is None or self.proc.poll() is not None:
            return
        try:
            asked = self.start("-shutdown")
            threading.Thread(target=asked.wait, daemon=True).start()
            self.proc.wait(CLOSE_S)
        except (OSError, subprocess.TimeoutExpired):
            pass
        for how in (signal.SIGTERM, signal.SIGKILL):             # what is left of it
            try:
                os.killpg(self.proc.pid, how)
            except OSError:
                return
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                continue

    def menu(self, _):
        return False

    # It reads the controllers itself.
    def pad(self, *_):
        pass

    def axes(self, *_):
        pass
