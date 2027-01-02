"""maOS on the Kubb: Steam (docs/KUBB.md, "Steam").

Its own full-screen interface, over maOS's page, like the games; it reads the
controllers itself, lent meanwhile. Installed once by tools/dock/install-steam.sh;
all it has (its account, its games) is in its own folder. The games it has
installed are in maOS's own library too, each opened without Steam's screen."""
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
FILES = USER / ".steam/debian-installation"
CLOSE_S = 9                                                      # the time it has to end by itself
SEND_S = 30                                                      # after a game: its saves go to Steam's servers
START_S = 180                                                    # a game without a window by then does not start
# 60 images a second at most: a game without a limit of its own heats the Kubb until it slows down.
CALM = {"DXVK_CONFIG": "dxgi.maxFrameRate=60;d3d9.maxFrameRate=60", "VKD3D_FRAME_RATE": "60"}
GAP_S = 20                                                       # between the steps Steam takes before a game's window
TOOLS = re.compile(r"Proton|Steam(works| Linux)")                # what Steam installs for the games


def games():
    """The games it has installed: [{"id", "name", "size"}]."""
    out = []
    for f in sorted((FILES / "steamapps").glob("appmanifest_*.acf")):
        try:
            got = dict(re.findall(r'\n\t"(appid|name|StateFlags|SizeOnDisk)"\s+"(.*)"', f.read_text("utf-8", "replace")))
            if int(got["StateFlags"]) & 4 and got["appid"].isdigit() and not TOOLS.match(got["name"]):      # 4: whole
                out.append({"id": got["appid"], "name": got["name"].replace('\\"', '"'), "size": int(got.get("SizeOnDisk", 0))})
        except (OSError, ValueError, KeyError):
            pass                          # being written
    return out


def cover(app):
    """The picture Steam keeps of a game, upright; None without one."""
    for name in ("library_600x900_french.jpg", "library_600x900.jpg", "library_capsule.jpg"):
        for f in (FILES / "appcache/librarycache" / app).rglob(name) if app.isdigit() else ():
            try:
                return f.read_bytes()
            except OSError:
                pass
    return None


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


def family(proc=pathlib.Path("/proc")):
    """The processes of the game Steam started, the first one first."""
    parent, out = {}, []
    for p in proc.glob("[0-9]*"):
        try:
            parent[int(p.name)] = int((p / "stat").read_text("utf-8", "replace").rsplit(")", 1)[1].split()[1])
            if b"SteamLaunch\0AppId=" in (p / "cmdline").read_bytes():
                out.append(int(p.name))
        except (OSError, ValueError, IndexError):
            pass                          # ended meanwhile
    for known in out:
        out += [p for p, its in parent.items() if its == known and p not in out]
    return out


def send(pids, how):
    for p in pids:
        try:
            os.kill(p, how)
        except OSError:
            pass


class Steam:
    """On the TV as a game is (maos-dock.py, Dock.game), without a save nor a pause."""
    frame = last = None
    name, program, options = "Steam", True, ("-gamepadui",)

    def __init__(self, dock):
        self.dock = dock
        self.proc = self.env = None
        self.state = "loading"
        self.done = self.stopping = False

    def tell(self, state, **more):
        print(f"steam: {state}", flush=True)
        self.state = state
        self.last = json.dumps(dict(state=state, name=self.name, program=self.program, **more))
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
            self.env = dict(os.environ, **CALM, HOME=str(USER), LANG="fr_FR.UTF-8", DISPLAY=os.environ.get("DISPLAY", ":0"),
                            PATH=f"{tmp}:{os.environ.get('PATH', '/usr/bin:/bin')}")
            if self.stopping:
                return self.tell("ended")
            self.dock.pads.lend(True)
            # A group of its own, to end all of it.
            self.proc = self.start(*self.options, start_new_session=True)
            if not self.appear() and not self.stopping:
                self.stop()
                self.proc.wait()
                return self.tell("ended", error=f"{self.name} ne peut pas démarrer")
            if self.proc.poll() is None and not self.stopping:
                self.tell("playing")
            if self.played() == 0 or self.stopping:
                self.tell("ended")
            else:
                self.tell("ended", error=f"{self.name} s'est arrêté")
        except OSError as e:
            print(f"steam: {e}", flush=True)
            self.tell("ended", error=f"{self.name} ne peut pas démarrer")
        finally:
            self.done = True
            self.dock.pads.lend(False)
            shutil.rmtree(tmp, ignore_errors=True)

    def start(self, *what, **more):
        return subprocess.Popen([STEAM, *what], env=self.env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **more)

    def appear(self):
        """Until its window is there: a few seconds, more when it brings itself up to date. False: it will not be."""
        try:
            windows = xwindow.Windows(None, self.env["DISPLAY"])
        except (OSError, AttributeError):
            return True
        try:
            while self.proc.poll() is None and not self.stopping and not windows.shown():
                if self.over():
                    return False
                time.sleep(.2)
        finally:
            windows.close()
        return True

    def over(self):
        return False

    def played(self):
        return self.proc.wait()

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
            self.proc.wait(self.close_s())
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

    def close_s(self):
        return CLOSE_S

    def menu(self, _):
        return False

    # It reads the controllers itself.
    def pad(self, *_):
        pass

    def axes(self, *_):
        pass


class Game(Steam):
    """One of its games. Steam stays out of sight, and leaves the controllers to the game: Home would open its
    store. Paused behind maOS's menu as the Kubb's own games are (dolphin.py)."""
    program = False

    def __init__(self, dock, app, name):
        super().__init__(dock)
        self.name, self.options = name, ("-silent", "-nojoy", "-applaunch", app)
        self.turn = threading.Lock()
        self.windows = None
        self.frames, self.seen = 0, None         # when it was last there
        self.since, self.gap = time.monotonic(), GAP_S

    def over(self):
        """It was there and is no more, or never came."""
        now = time.monotonic()
        if in_game():
            self.seen = now
        return now - self.seen > self.gap if self.seen else now - self.since > START_S

    def played(self):
        self.gap = 2                         # on the screen: no more steps before it
        while self.proc.poll() is None:
            if self.over():
                self.stop()                  # left by its own menu: Steam goes with it
            time.sleep(.3)
        return self.proc.returncode

    def pause(self):
        with self.turn:
            if self.state != "playing" or self.stopping:
                return
            pids = family()
            if not pids:                     # a window of Steam's own
                return self.stop()
            try:
                self.windows = self.windows or xwindow.Windows(None, self.env["DISPLAY"])
                send(pids, signal.SIGSTOP)
                self.frame = self.windows.picture()
                self.windows.hide()
            except (OSError, AttributeError) as e:
                print(f"steam: pause: {e}", flush=True)
                send(pids, signal.SIGCONT)
                return
            self.frames += 1
            self.tell("paused", has_state=False, can_save=False, frame=f"/dock/game-frame?{self.frames}" if self.frame else "")

    def menu(self, action):
        if self.state != "paused" or action not in ("resume", "quit"):
            return False
        if action == "quit":
            self.stop()
            return True
        with self.turn:
            self.frame = None
            self.windows.show()
            send(reversed(family()), signal.SIGCONT)
            self.tell("playing")
        return True

    def close_s(self):
        return SEND_S

    def end(self):
        with self.turn:
            self.tell("closing")
            for how in (signal.SIGTERM, signal.SIGKILL):
                pids = family()
                send(pids, how)
                send(pids, signal.SIGCONT)
                until = time.monotonic() + 4
                while in_game() and time.monotonic() < until:
                    time.sleep(.1)
            super().end()
            if self.windows:
                self.windows.close()
                self.windows = None
