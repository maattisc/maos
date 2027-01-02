"""maOS on the Kubb: Ocarina of Time at 60 pictures a second (docs/KUBB.md, "Ocarina of Time").

On the Nintendo 64 the game draws 17 to 20 pictures a second, however fast the
machine. Ship of Harkinian is that game rebuilt for computers: it draws those in
between. It takes everything else from the profile's own copy of the game, made
ready once. Run as Dolphin is (dolphin.py): a program with its window, stopped behind
the pause menu. It reads the controllers itself, lent for the time of the game.

The save is a zip of its files, one for each of the game's three, in "<game>.srm"."""
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import tempfile
import time
import zipfile

import dolphin
import saves
import server

VERSION = "9.3.3"
URL = f"https://github.com/HarbourMasters/Shipwright/releases/download/{VERSION}/SoH-Dewey-Delta.appimage"
SHA256 = "31f2acdb490b4655c7de48238bd968ed5c45ec8bb998fce15355b606d37b1eb2"
GAMES = {"cfbb98d392e4a9d39da8285d10cbef3974c2f012"}             # the European one, 1.1 (SHA-1): in French
TITLE = b"THE LEGEND OF ZELDA "
CACHE = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "maos-dock"
USER = pathlib.Path.home() / ".local/share/maos-soh"             # its own folder: settings, the game made ready
SAVE = re.compile(r"^(file[1-3]|global)\.sav$")
READY_S = 120                                    # to make the game ready (9 s on the Kubb)
SETTINGS = {"Languages": 2, "InterpolationFPS": 60, "MatchRefreshRate": 0}       # 2: French


def plays(local, rom):
    """Whether this game is one it knows."""
    if not rom.endswith(".z64"):
        return False
    try:
        with open(local.rom(rom), "rb") as f:
            head = f.read(64)
            return head[0x20:0x34] == TITLE and hashlib.sha1(head + f.read()).hexdigest() in GAMES
    except OSError:
        return False


def program():
    """Where it is: its published release, downloaded and unpacked once."""
    place = CACHE / f"soh-{VERSION}"
    if (place / "usr/bin/soh.elf").is_file():
        return place
    with server.ask(URL) as r:
        data = r.read(128 << 20)
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise OSError("Ship of Harkinian is not the pinned one")
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        f = pathlib.Path(tmp) / "soh.appimage"
        f.write_bytes(data)
        f.chmod(0o700)
        try:
            subprocess.run([f, "--appimage-extract"], cwd=tmp, check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.SubprocessError as e:
            raise OSError(f"Ship of Harkinian: {e}") from None
        for old in CACHE.glob("soh-*"):
            shutil.rmtree(old, ignore_errors=True)
        os.replace(pathlib.Path(tmp) / "squashfs-root", place)
    return place


def environment(place, home, **more):
    return dict(os.environ, SHIP_HOME=str(home), LD_LIBRARY_PATH=str(place / "usr/lib"), **more)


def whole_zip(f):
    try:
        with zipfile.ZipFile(f) as z:
            return z.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False


def make_ready(place, game):
    """What it takes from the game, out of sight, the first time and after a new version of it."""
    made, mark = USER / "oot.o2r", USER / "made.json"
    want = {"version": VERSION, "size": game.stat().st_size, "game": hashlib.sha1(game.read_bytes()).hexdigest()}
    try:
        if made.is_file() and json.loads(mark.read_text()) == want:
            return
    except (OSError, ValueError):
        pass
    USER.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=USER) as tmp:
        out, p = pathlib.Path(tmp) / "oot.o2r", None
        try:
            p = subprocess.Popen([place / "usr/bin/soh.elf", str(game)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 cwd=tmp, env=environment(place, tmp, SDL_VIDEODRIVER="offscreen", SDL_AUDIODRIVER="dummy"))
            end = time.monotonic() + READY_S
            while not whole_zip(out):
                if p.poll() is not None or time.monotonic() > end:
                    raise OSError("the game could not be made ready")
                time.sleep(0.5)
        finally:
            if p and p.poll() is None:
                p.send_signal(signal.SIGTERM)
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        os.replace(out, made)
    saves.write(mark, json.dumps(want).encode())


def settings():
    """Ours over its own, which it keeps in the same file (the controllers' buttons)."""
    f = USER / "shipofharkinian.json"
    try:
        all_ = json.loads(f.read_text())
        all_.setdefault("CVars", {}).setdefault("gSettings", {}).update(SETTINGS)
        all_.setdefault("Window", {}).setdefault("Fullscreen", {})["Enabled"] = True
    except (OSError, ValueError, AttributeError):
        all_ = {"CVars": {"gSettings": dict(SETTINGS)}, "Window": {"Fullscreen": {"Enabled": True}}}
    saves.write(f, json.dumps(all_).encode())


class Soh(dolphin.Dolphin):
    core, out = "soh", USER / "card.json"

    def __init__(self, *args):
        super().__init__(*args)
        self.user = USER

    @staticmethod
    def cards():
        """Its save files now; none until a game is begun."""
        out = {f.name: f.read_bytes() for f in (USER / "Save").glob("*.sav") if SAVE.match(f.name)}
        return out if any(n != "global.sav" for n in out) else {}

    @staticmethod
    def whole(card):
        try:
            return all(isinstance(json.loads(data), dict) for data in card.values())
        except ValueError:
            return False

    @staticmethod
    def place(name):
        return USER / "Save" / name

    def unpack(self, data):
        if not zipfile.is_zipfile(io.BytesIO(data)):     # the emulator's, from before: not for it, kept
            f = saves.KEPT / f"{self.profile}-{self.rom}.emulator.srm"
            if not f.exists():
                saves.write(f, data)
            return {}
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            card = {n: z.read(n) for n in z.namelist() if SAVE.match(n) and z.getinfo(n).file_size <= 16 << 20}
        if not card:
            raise zipfile.BadZipFile("not its save")     # never started from nothing over a save
        return card

    def clear(self):
        shutil.rmtree(USER / "Save", ignore_errors=True)

    def command(self, game):
        place = program()
        make_ready(place, game)
        settings()
        return [place / "usr/bin/soh.elf"], environment(place, USER, SDL_VIDEODRIVER="x11", DISPLAY=os.environ.get("DISPLAY", ":0"))

    def run(self):
        self.dock.pads.lend(True)
        try:
            super().run()
        finally:
            self.dock.pads.lend(False)

    # It reads the controllers itself.
    def pad(self, *_):
        pass

    def axes(self, *_):
        pass
