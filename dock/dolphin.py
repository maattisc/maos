"""maOS on the Dock: a GameCube game on the TV, in Dolphin (docs/DOCKED.md, "GameCube").

The console has the game, installed from the Bibliothèque like any other, and
its saves. A disc is up to 1.4 GB and the link gives 4 MB/s: the Dock keeps a
copy after the first time (COPIES), for as long as the console has the game.
The memory card is the profile's save on the console ("<game>.srm", a zip of
its .gci files): it comes at the start, and goes back each time the game
writes on it. Every
controller comes to Dolphin by a named pipe (its "Pipe" input), the console's
and the Dock's own (pads.py) alike: the buttons as for the other games, and the
sticks and triggers as far as they are pushed (maosAppAxes). Home is the TV's
pause menu: Dolphin is stopped where it is and its window put away
(xwindow.py), as it has no way to be told so from outside.
"""
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import threading
import time
import zipfile

import saves
import xwindow

DOLPHIN = "/usr/games/dolphin-emu"               # Debian's place, not in a service's PATH
PADS = 4
USER = pathlib.Path.home() / ".local/share/maos-dolphin"        # Dolphin's own folder, apart from any other Dolphin
OUT = USER / "card.json"                         # whose memory card is in Dolphin, and what the console has of it
COPIES = pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "maos-dock/games"
CARD = re.compile(r"^(EUR|USA|JAP)/[^/\\\x00-\x1f]+\.gci$")
# By place, as on a DualShock: Cross accelerates, Square brakes.
BUTTONS = {"south": "A", "west": "B", "east": "X", "north": "Y", "r1": "Z", "start": "START",
           "l1": "L", "l2": "L", "r2": "R", "up": "D_UP", "down": "D_DOWN", "left": "D_LEFT", "right": "D_RIGHT"}
CROSS = ("up", "down", "left", "right")

PIPE = """Device = Pipe/0/maos%d
Buttons/A = `Button A`
Buttons/B = `Button B`
Buttons/X = `Button X`
Buttons/Y = `Button Y`
Buttons/Z = `Button Z`
Buttons/Start = `Button START`
Main Stick/Up = `Axis MAIN Y +`
Main Stick/Down = `Axis MAIN Y -`
Main Stick/Left = `Axis MAIN X -`
Main Stick/Right = `Axis MAIN X +`
Main Stick/Dead Zone = 8.
C-Stick/Up = `Axis C Y +`
C-Stick/Down = `Axis C Y -`
C-Stick/Left = `Axis C X -`
C-Stick/Right = `Axis C X +`
Triggers/L = `Button L`
Triggers/R = `Button R`
Triggers/L-Analog = `Axis L +`
Triggers/R-Analog = `Axis R +`
D-Pad/Up = `Button D_UP`
D-Pad/Down = `Button D_DOWN`
D-Pad/Left = `Button D_LEFT`
D-Pad/Right = `Button D_RIGHT`
"""
def axis(v):
    """-100..100, as the console says it, to the pipe's 0..1 (0.5: the middle)."""
    return f"{0.5 + max(-100, min(100, int(v))) / 200:.3f}"


def pack(card):
    """A memory card {name: bytes} as the console's save."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(card):
            z.writestr(zipfile.ZipInfo(name), card[name], zipfile.ZIP_DEFLATED)     # no date: the same card, the same save
    return out.getvalue()


def unpack(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        card = {n: z.read(n) for n in z.namelist() if CARD.match(n) and z.getinfo(n).file_size <= 16 << 20}
    if not card:
        raise zipfile.BadZipFile("not a memory card")    # never started from nothing over a save
    return card


def cards():
    """The memory card as Dolphin has it now: {"EUR/<file>.gci": bytes}."""
    out = {}
    for f in (USER / "GC").glob("*/Card A/*.gci"):
        name = f"{f.parent.parent.name}/{f.name}"
        if CARD.match(name):
            out[name] = f.read_bytes()
    return out


def look(card):
    """What tells a memory card from another."""
    h = hashlib.sha256()
    for name in sorted(card):
        h.update(f"{name}\0{len(card[name])}\0".encode() + card[name])
    return h.hexdigest()


def whole(card):
    """No file empty or cut short (a power cut): its header says how many blocks follow."""
    return all(b and (len(b) < 64 or len(b) == 64 + 8192 * int.from_bytes(b[56:58], "big")) for b in card.values())


def aside(card, rom, profile):
    """A damaged card never goes over a good one: put aside, not erased."""
    saves.write(saves.KEPT / f"{time.strftime('%Y%m%d-%H%M%S')}-{profile}-{rom}.damaged", pack(card))
    print("game: dolphin: a damaged memory card, put aside", flush=True)


def recover(console, own=None):
    """This shell stopped during a game: what the game wrote last was not sent.
    own: the Dock's own console, for a game of its own."""
    try:
        out = json.loads(OUT.read_text())
        if out.get("own"):
            if own is None:
                return                           # kept in Dolphin until it is asked with it
            console = own
        card = cards()
        if card and look(card) != out["look"] and not whole(card):
            aside(card, out["rom"], out["profile"])
        elif card and look(card) != out["look"]:
            saves.give(console, "srm", "dolphin", out["rom"], out["profile"], pack(card), out["base"])
            print("game: dolphin: the save of a game cut short is found again", flush=True)
        OUT.unlink()
    except FileNotFoundError:
        pass


def tidy(files):
    """The copies of games the console no longer has go."""
    for f in COPIES.glob("*"):
        if f.name.removesuffix(".part") not in files:
            f.unlink()
            print("game: dolphin: a copy is gone, as its game on the console", flush=True)


class Dolphin:
    """The same face as maos-dock's Game: playing, pad, axes, pause, stop, menu."""

    def __init__(self, dock, console, rom, profile, name):
        self.dock, self.console, self.rom, self.profile = dock, console, rom, profile
        self.name = name
        self.game = COPIES / rom
        self.stopping = False
        self.card = {}                           # the memory card as last given to the console (or kept)
        self.base = ""                           # the console's own save, by its mark
        self.user = USER
        self.fds = {}
        self.down = {}                           # per player: the buttons held, by maOS's names
        self.sticks = {}                         # per player: the left stick away from its middle
        self.lock = threading.Lock()
        self.proc = None
        self.state = "loading"
        self.done = False
        self.windows = None
        self.frame = None                        # the picture behind the pause menu (BMP)
        self.frames = 0
        self.last = None                         # what the page was last told
        self.saving = threading.Lock()
        self.turn = threading.RLock()            # one pause, resume or end at a time

    def setup(self):
        pipes = self.user / "Pipes"
        pipes.mkdir(parents=True, exist_ok=True)
        (self.user / "Config").mkdir(exist_ok=True)
        ini = ""
        for i in range(1, PADS + 1):
            p = pipes / f"maos{i}"
            if not p.is_fifo():
                p.unlink(missing_ok=True)
                os.mkfifo(p, 0o600)
            ini += f"[GCPad{i}]\n" + PIPE % i
        (self.user / "Config/GCPadNew.ini").write_text(ini)
        return [6] * PADS                        # one in every port, always: who plays is maOS's to say (pads.py)

    def copy(self):
        """The game here, from the console the first time; what came already is kept."""
        if self.console.local:                   # it is here
            self.game = self.console.rom(self.rom)
            return
        def piece(offset):
            got = self.console.piece("rom", "dolphin", self.rom, self.profile, offset)
            if got is None:
                raise FileNotFoundError(self.rom)
            return got
        COPIES.mkdir(parents=True, exist_ok=True)
        first, size = piece(0)                   # the disc's own checksums are in it: enough to tell two games apart
        part = self.game.with_name(self.rom + ".part")
        for f in (self.game, part):
            if f.is_file():
                with open(f, "rb") as h:
                    if h.read(len(first)) != first or (f == self.game and f.stat().st_size != size):
                        f.unlink()
        if self.game.is_file():
            return
        if shutil.disk_usage(COPIES).free < size + (1 << 30):
            raise OSError("no room for the copy")
        with open(part, "ab") as h:
            at, told = h.tell(), -1
            while at < size and not self.stopping:
                data = first if at == 0 else piece(at)[0]
                if not data:
                    raise OSError("the console stopped giving the game")
                h.write(data)
                at += len(data)
                if 100 * at // size != told:
                    told = 100 * at // size
                    self.tell("loading", progress=told, copy=True)
        if at == size:
            os.replace(part, self.game)

    def insert_card(self):
        """The profile's memory card, from the console, in place of the last one."""
        recover(None, getattr(self.dock, "local", None))    # kept first, then given (or not) by the one rule
        if not self.console.local:
            saves.settle(self.console)
        got = self.console.read("srm", "dolphin", self.rom, self.profile)
        self.card = unpack(got[0]) if got else {}
        self.base = saves.mark(got[0]) if got else ""
        shutil.rmtree(self.user / "GC", ignore_errors=True)
        for name, data in self.card.items():
            region, file = name.split("/")
            f = self.user / "GC" / region / "Card A" / file
            saves.write(f, data)
        self.note()

    def note(self):
        saves.write(OUT, json.dumps({"own": self.console.local, "rom": self.rom, "profile": self.profile, "base": self.base,
                                     "look": look(self.card)}).encode())

    def save(self):
        """What the game wrote, to the console; kept here until it is there to take it."""
        with self.saving:
            card = cards()
            if not card or card == self.card:
                return
            if not whole(card):
                if self.proc.poll() is not None:     # else it is still being written
                    aside(card, self.rom, self.profile)
                return
            data = pack(card)
            if saves.give(self.console, "srm", "dolphin", self.rom, self.profile, data, self.base):
                self.base = saves.mark(data)
            self.card = card
            self.note()

    def watch(self):
        """Its memory card, looked at every few seconds: sent once it stays the same."""
        last = self.card
        while self.proc.poll() is None:
            time.sleep(4)
            try:
                now = cards()
                if now == last and now != self.card:
                    self.save()
                last = now
            except OSError as e:
                print(f"game: dolphin: save: {e}", flush=True)

    def tell(self, state, **more):
        if state != self.state or not self.last:
            print(f"game: dolphin {state}", flush=True)
        self.state = state
        self.last = json.dumps(dict(state=state, name=self.name, can_save=False, **more))
        self.dock.to_pages("maosDockGame", [self.last])

    def run(self):
        try:
            self.tell("loading", progress=0)
            self.copy()
            if self.stopping:
                return self.tell("ended")
            self.insert_card()
            kinds = self.setup()
            args = [DOLPHIN, "-b", "-u", str(self.user), "-e", str(self.game), "-v", "Vulkan"]
            for k, v in (("Dolphin.Analytics.PermissionAsked", True), ("Dolphin.Analytics.Enabled", False),
                         ("Dolphin.Display.Fullscreen", True), ("Dolphin.Interface.ConfirmStop", False),
                         ("Dolphin.Input.BackgroundInput", True),
                         ("Dolphin.Core.SelectedLanguage", 2),          # games in several languages: French
                         ("GFX.Settings.InternalResolution", 3),
                         ("GFX.Settings.ShaderCompilationMode", 2),
                         *((f"Dolphin.Core.SIDevice{i}", k) for i, k in enumerate(kinds))):
                args += ["-C", f"{k}={v}"]
            env = dict(os.environ, QT_QPA_PLATFORM="xcb", DISPLAY=os.environ.get("DISPLAY", ":0"))
            self.proc = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.pad_mode("game")
            self.tell("playing")
            threading.Thread(target=self.watch, daemon=True).start()
            self.proc.wait()
            self.save()                          # the last of it
            OUT.unlink(missing_ok=True)
            self.tell("ended")
        except FileNotFoundError as e:
            print(f"game: dolphin: not there: {e}", flush=True)
            self.tell("ended", error="Ce jeu n'est pas sur la console")
        except (OSError, zipfile.BadZipFile) as e:
            print(f"game: dolphin: {e}", flush=True)
            self.tell("ended", error="Ce jeu ne peut pas démarrer sur la télé")
        finally:
            self.done = True
            for fd in self.fds.values():
                os.close(fd)
            self.fds = {}
            self.pad_mode("")

    def playing(self):
        return self.state == "playing"

    def pad_mode(self, mode):
        try:
            if self.console:
                self.console.send({"t": "pad", "mode": mode})
        except OSError:
            pass

    def write(self, player, line):
        """One line to a controller's pipe; Dolphin not reading (yet): dropped."""
        if not 0 <= player < PADS or self.done:
            return
        try:
            if player not in self.fds:
                self.fds[player] = os.open(self.user / f"Pipes/maos{player + 1}", os.O_WRONLY | os.O_NONBLOCK)
            os.write(self.fds[player], (line + "\n").encode())
        except OSError:
            fd = self.fds.pop(player, None)
            if fd is not None:
                os.close(fd)

    def pad(self, player, button, pressed):
        if not isinstance(player, int) or button not in BUTTONS:
            return
        with self.lock:
            # The console says the left stick as the cross too: only a real cross goes.
            if button in CROSS and pressed and self.sticks.get(player):
                return
            down = self.down.setdefault(player, set())
            (down.add if pressed else down.discard)(button)
            name = BUTTONS[button]
            held = any(BUTTONS[b] == name for b in down)          # L1 and L2 are both L
            self.write(player, ("PRESS " if held else "RELEASE ") + name)

    def axes(self, player, lx, ly, rx, ry, l2, r2):
        if not isinstance(player, int):
            return
        with self.lock:
            self.sticks[player] = max(abs(lx), abs(ly)) > 30
            self.write(player, f"SET MAIN {axis(lx)} {axis(-ly)}")
            self.write(player, f"SET C {axis(rx)} {axis(-ry)}")
            self.write(player, f"SET L {max(0, min(100, int(l2))) / 100:.3f}")
            self.write(player, f"SET R {max(0, min(100, int(r2))) / 100:.3f}")

    def neutral(self):
        """Nothing stays pushed."""
        for player in range(PADS):
            for b in list(self.down.get(player, ())):
                self.pad(player, b, False)
            self.axes(player, 0, 0, 0, 0, 0, 0)

    def window(self):
        if self.windows is None:
            self.windows = xwindow.Windows(self.proc.pid, os.environ.get("DISPLAY", ":0"))
        return self.windows

    def pause(self):
        """Home: as on the console, the game still behind the menu (its picture)."""
        if self.state == "loading":
            self.stopping = self.proc is None    # Home during the copy: it goes on from there next time
        with self.turn:
            if self.state != "playing":
                return
            try:
                w = self.window()
                if not w.shown():
                    return                       # not on the screen yet
                self.neutral()
                time.sleep(0.05)                 # Dolphin takes that in, then stops where it is
                self.proc.send_signal(signal.SIGSTOP)
                self.frame = w.picture()
                w.hide()
            except (OSError, AttributeError) as e:
                print(f"game: dolphin: pause: {e}", flush=True)
                self.proc.send_signal(signal.SIGCONT)
                return
            self.frames += 1
            self.pad_mode("")                    # the menu's words, to the page
            self.tell("paused", has_state=False, frame=f"/dock/game-frame?{self.frames}" if self.frame else "")

    def resume(self):
        with self.turn:
            if self.state != "paused":
                return
            self.frame = None
            self.window().show()
            self.proc.send_signal(signal.SIGCONT)
            self.pad_mode("game")
            self.tell("playing")

    def menu(self, action):
        if self.state != "paused":
            return False
        if action == "resume":
            self.resume()
        elif action == "quit":
            self.stop()
        else:
            return False
        return True

    def left(self):
        """The console left: the Dock's own controllers go on, and the menu went with its page."""
        self.resume()
        self.neutral()

    def back(self, console):
        """The console is there again: its buttons to the game, and to it what was kept."""
        self.console = console
        threading.Thread(target=self.again, daemon=True).start()
        if self.playing():
            self.pad_mode("game")

    def again(self):
        with self.saving:
            try:
                saves.settle(self.console)
                got = self.console.read("srm", "dolphin", self.rom, self.profile)
                self.base = saves.mark(got[0]) if got else ""
                self.note()
            except (OSError, ValueError) as e:
                print(f"game: dolphin: save: {e}", flush=True)

    def stop(self):
        threading.Thread(target=self.end, daemon=True).start()

    def end(self):
        """Asked to end, so that it writes its memory card; it sometimes needs asking twice."""
        with self.turn:
            for how, wait in ((signal.SIGTERM, 4), (signal.SIGTERM, 3), (signal.SIGKILL, 2)):
                if self.proc is None or self.proc.poll() is not None:
                    return
                self.proc.send_signal(how)
                self.proc.send_signal(signal.SIGCONT)
                try:
                    self.proc.wait(wait)
                except subprocess.TimeoutExpired:
                    continue
