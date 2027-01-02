"""maOS on the Kubb: a GameCube or Wii game on the TV, in Dolphin (docs/KUBB.md, "GameCube and Wii").

The memory card is the profile's save ("<game>.srm", a zip of its .gci files;
of the Wii's own memory, the game's files): it is put in Dolphin at the start, and saved each time the game writes on it.
Every controller comes to Dolphin by a named pipe (its "Pipe" input), from
pads.py: the buttons as for the other games, and the sticks and triggers as far
as they are pushed (maosAppAxes). Home is the TV's pause menu: Dolphin is stopped where it is and its window put away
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
import zlib

import packages
import saves
import xwindow

DOLPHIN = "/usr/games/dolphin-emu"               # Debian's place, not in a service's PATH
PADS = 4
USER = pathlib.Path.home() / ".local/share/maos-dolphin"        # Dolphin's own folder, apart from any other Dolphin
OUT = USER / "card.json"                         # whose memory card is in Dolphin, and as it was last saved
CARD = re.compile(r"^(EUR|USA|JAP)/[^/\\\x00-\x1f]+\.gci$|"
                  r"^Wii/0001000[04]/[0-9a-f]{8}(/(?!\.{1,2}(/|$))[^/\\\x00-\x1f]+)+$")       # Wii/<kind>/<the game's number>/<file>
WII = USER / "Wii"                               # the Wii's memory
KINDS = ("00010000", "00010004")                 # its discs' games; those that bring a channel too (Mario Kart Wii)
GFX = """[Settings]
InternalResolution = 3
ShaderCompilationMode = 2
"""
# "wide" in its game.json: a GameCube game made for a square screen sees more at the sides.
WIDE = """wideScreenHack = True
AspectRatio = 1
"""
# By place, as on a DualShock: Cross accelerates, Square brakes.
BUTTONS = {"south": "A", "west": "B", "east": "X", "north": "Y", "r1": "Z", "start": "START",
           "l1": "L", "l2": "L", "r2": "R", "up": "D_UP", "down": "D_DOWN", "left": "D_LEFT", "right": "D_RIGHT"}
WIIMOTES = ("Wiimote1", "Wiimote2", "Wiimote3", "Wiimote4", "BalanceBoard")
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


def pipe(invert):
    """A GameCube controller; a game whose camera turns the wrong way ("invert" in its
    game.json: x, y or xy) has its right stick the other way round."""
    out = PIPE
    for a in "XY":
        if a.lower() in invert:
            out = out.replace(f"`Axis C {a} -`", "`was -`").replace(f"`Axis C {a} +`", f"`Axis C {a} -`").replace("`was -`", f"`Axis C {a} +`")
    return out


# A game for the Wii Remote and its Nunchuk ("controller": "wiimote" in its game.json): the right
# stick points, East and R1 swing the Remote; the left stick is the Nunchuk's, and leans it too.
WII_BUTTONS = {"south": "A", "west": "X", "north": "Y", "east": "B", "r1": "Z", "l1": "L", "select": "R", "start": "START",
               "up": "D_UP", "down": "D_DOWN", "left": "D_LEFT", "right": "D_RIGHT"}
WIIMOTE = """Source = 1
Device = Pipe/0/maos%d
Buttons/A = `Button A`
Buttons/B = `Axis R +`
Buttons/1 = `Button X`
Buttons/2 = `Button Y`
Buttons/- = `Button R`
Buttons/+ = `Button START`
D-Pad/Up = `Button D_UP`
D-Pad/Down = `Button D_DOWN`
D-Pad/Left = `Button D_LEFT`
D-Pad/Right = `Button D_RIGHT`
IR/Up = `Axis C Y +`
IR/Down = `Axis C Y -`
IR/Left = `Axis C X -`
IR/Right = `Axis C X +`
IR/Dead Zone = 8.
IR/Relative Input = True
IR/Total Yaw = 18.
Swing/Right = `Button B`
Swing/Down = `Button Z`
Extension = Nunchuk
Extension/Attach MotionPlus = False
Nunchuk/Buttons/C = `Button L`
Nunchuk/Buttons/Z = `Axis L +`
Nunchuk/Stick/Up = `Axis MAIN Y +`
Nunchuk/Stick/Down = `Axis MAIN Y -`
Nunchuk/Stick/Left = `Axis MAIN X -`
Nunchuk/Stick/Right = `Axis MAIN X +`
Nunchuk/Stick/Dead Zone = 8.
Nunchuk/Tilt/Forward = `Axis MAIN Y +`
Nunchuk/Tilt/Backward = `Axis MAIN Y -`
Nunchuk/Tilt/Left = `Axis MAIN X -`
Nunchuk/Tilt/Right = `Axis MAIN X +`
Nunchuk/Tilt/Dead Zone = 8.
"""


def axis(v):
    """-100..100, as pads.py says it, to the pipe's 0..1 (0.5: the middle)."""
    return f"{0.5 + max(-100, min(100, int(v))) / 200:.3f}"


def pack(card):
    """A memory card {name: bytes} as a save."""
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


def place(name):
    """Where a file of a memory card is in Dolphin."""
    first, rest = name.split("/", 1)
    if first == "Wii":
        kind, number, file = rest.split("/", 2)
        return WII / "title" / kind / number / "data" / file
    return USER / "GC" / first / "Card A" / rest


def cards():
    """The memory card as Dolphin has it now: {"EUR/<file>.gci": bytes}, {"Wii/<kind>/<number>/<file>": bytes}."""
    out = {}
    for data in (d for kind in KINDS for d in (WII / "title" / kind).glob("*/data")):
        for f in data.rglob("*"):
            name = f"Wii/{data.parent.parent.name}/{data.parent.name}/{f.relative_to(data).as_posix()}"
            if f.is_file() and CARD.match(name):
                out[name] = f.read_bytes()
    for f in (USER / "GC").glob("*/Card A/*.gci"):
        name = f"{f.parent.parent.name}/{f.name}"
        if CARD.match(name):
            out[name] = f.read_bytes()
    return out


def wii_in_french():
    """The Wii's own settings: its language, which Dolphin takes from there only."""
    f = WII / "shared2/sys/SYSCONF"
    key, french = b"\x66IPL.LNG", b"\3"
    try:
        old = f.read_bytes()
    except FileNotFoundError:
        old = b""
    at = old.find(key) + len(key)
    if at >= len(key):
        new = old[:at] + french + old[at + 1:]
    else:                                        # none yet: that alone, Dolphin adds the rest
        item = key + french
        new = b"SCv0" + b"".join(n.to_bytes(2, "big") for n in (1, 10, 10 + len(item))) + item
        new = new.ljust(0x4000 - 4, b"\0") + b"SCed"
    if new != old:
        saves.write(f, new)


def gamecube_at_60(user):
    """The GameCube's own settings, as Dolphin makes them, and "60 Hz" chosen: a European game
    that asks (or looks) takes it, where it took 50."""
    own = bytearray(20) + b"\0\x40\0\x2c" + b"DOLPHINSLOTADOLPHINSLOTB" + bytes(14) + b"nm" + bytes(4)
    words = [int.from_bytes(own[i:i + 2], "big") for i in range(16, 24, 2)]
    own[4:8] = b"".join((sum(w) & 0xffff).to_bytes(2, "big") for w in (words, [0xffff - w for w in words]))
    saves.write(user / "GC/SRAM.raw", bytes(own))


def look(card):
    """What tells a memory card from another."""
    h = hashlib.sha256()
    for name in sorted(card):
        h.update(f"{name}\0{len(card[name])}\0".encode() + card[name])
    return h.hexdigest()


def whole(card):
    """No file empty or cut short (a power cut): its header says how many blocks follow.
    The Wii's files say nothing of the kind, and may be empty: not all of them."""
    if all(name.startswith("Wii/") for name in card):
        return any(card.values())
    return all(b and (len(b) < 64 or len(b) == 64 + 8192 * int.from_bytes(b[56:58], "big"))
               for name, b in card.items() if not name.startswith("Wii/"))


def aside(card, rom, profile, core="dolphin"):
    """A damaged card never goes over a good one: put aside, not erased."""
    saves.write(saves.KEPT / f"{time.strftime('%Y%m%d-%H%M%S')}-{profile}-{rom}.damaged", pack(card))
    print(f"game: {core}: a damaged memory card, put aside", flush=True)


def recover(local, kind=None):
    """This shell stopped during a game: what the game wrote last was not saved."""
    kind = kind or Dolphin
    try:
        out = json.loads(kind.out.read_text())
        card = kind.cards()
        if card and look(card) != out["look"] and not kind.whole(card):
            aside(card, out["rom"], out["profile"], kind.core)
        elif card and look(card) != out["look"]:
            what = ("srm", kind.core, out["rom"], out["profile"], pack(card))
            if not saves.put(local, *what) and not saves.aside(*what):
                raise OSError("no room for the last game's save")      # it stays here: no other game over it
            print(f"game: {kind.core}: the save of a game cut short is found again", flush=True)
        kind.out.unlink()
    except FileNotFoundError:
        pass


class Dolphin:
    """The same face as maos-dock's Game: playing, pad, axes, pause, stop, menu.
    What soh.py does its own way: the names and the small methods just below, and command()."""

    core, out = "dolphin", OUT
    cards, whole, place = staticmethod(cards), staticmethod(whole), staticmethod(place)

    def unpack(self, data):
        return unpack(data)

    def clear(self):
        shutil.rmtree(self.user / "GC", ignore_errors=True)
        for kind in KINDS:
            shutil.rmtree(WII / "title" / kind, ignore_errors=True)

    def __init__(self, dock, local, rom, profile, name):
        self.dock, self.local, self.rom, self.profile = dock, local, rom, profile
        self.name = name
        info = packages.info(local.home, rom) if local else {}
        self.wiimote = info.get("controller") == "wiimote"
        self.invert = info["invert"] if info.get("invert") in ("x", "y", "xy") else ""
        self.wide = info.get("wide") is True
        self.buttons = WII_BUTTONS if self.wiimote else BUTTONS
        self.card = {}                           # the memory card as last saved
        self.failed = None                       # the one that could not be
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
        ini = wii = ""
        for i in range(1, PADS + 1):
            p = pipes / f"maos{i}"
            if not p.is_fifo():
                p.unlink(missing_ok=True)
                os.mkfifo(p, 0o600)
            ini += f"[GCPad{i}]\n" + pipe(self.invert) % i
            wii += f"[Wiimote{i}]\n" + WIIMOTE % i
        (self.user / "Config/GCPadNew.ini").write_text(ini)
        # Most of the Wii's games take the GameCube's controllers too: no Wii Remote beside them.
        none = "".join(f"[{w}]\nSource = 0\n" for w in WIIMOTES)
        (self.user / "Config/WiimoteNew.ini").write_text(wii + "[BalanceBoard]\nSource = 0\n" if self.wiimote else none)
        (self.user / "Config/GFX.ini").write_text(GFX + (WIDE if self.wide else ""))
        gamecube_at_60(self.user)
        wii_in_french()
        return [0 if self.wiimote else 6] * PADS                        # one in every port, always: who plays is maOS's to say (pads.py)

    def insert_card(self):
        """The profile's memory card, in place of the last one."""
        recover(self.local, type(self))
        got = self.local.read("srm", self.core, self.rom, self.profile)
        self.card = self.unpack(got[0]) if got else {}
        self.clear()
        for name, data in self.card.items():
            saves.write(self.place(name), data)
        self.note()

    def note(self):
        saves.write(self.out, json.dumps({"rom": self.rom, "profile": self.profile, "look": look(self.card)}).encode())

    def save(self):
        """What the game wrote."""
        with self.saving:
            card = self.cards()
            if not card or card == self.card:
                return
            if not self.whole(card):
                if self.proc.poll() is not None:     # else it is still being written
                    aside(card, self.rom, self.profile, self.core)
                return
            what = (self.local, "srm", self.core, self.rom, self.profile, pack(card))
            # Put aside once, then tried again as long as the game goes on.
            if (saves.put if card == self.failed else saves.give)(*what):
                self.card, self.failed = card, None
                self.note()
            else:
                self.failed = card

    def watch(self):
        """Its memory card, looked at every few seconds: sent once it stays the same."""
        last = self.card
        while self.proc.poll() is None:
            time.sleep(4)
            try:
                now = self.cards()
                if now == last and now != self.card:
                    self.save()
                last = now
            except OSError as e:
                print(f"game: {self.core}: save: {e}", flush=True)

    def tell(self, state, **more):
        if state != self.state or not self.last:
            print(f"game: {self.core} {state}", flush=True)
        self.state = state
        self.last = json.dumps(dict(state=state, name=self.name, can_save=False, **more))
        self.dock.to_pages("maosDockGame", [self.last])

    def command(self, game):
        """(what to start, its environment)"""
        kinds = self.setup()
        args = [DOLPHIN, "-b", "-u", str(self.user), "-v", "Vulkan"]
        for f in (game, *packages.discs(self.local.home, self.rom)):
            args += ["-e", str(f)]
        for k, v in (("Dolphin.Analytics.PermissionAsked", True), ("Dolphin.Analytics.Enabled", False),
                     ("Dolphin.Display.Fullscreen", True), ("Dolphin.Interface.ConfirmStop", False),
                     ("Dolphin.Input.BackgroundInput", True),
                     ("Dolphin.Interface.SkipNKitWarning", True),              # a question no controller answers
                     ("Dolphin.Core.SelectedLanguage", 2),              # games in several languages: French
                     ("Dolphin.Core.AutoDiscChange", True),             # the next disc, when the game asks for it
                     *((f"Dolphin.Core.SIDevice{i}", k) for i, k in enumerate(kinds))):
            args += ["-C", f"{k}={v}"]
        return args, dict(os.environ, QT_QPA_PLATFORM="xcb", DISPLAY=os.environ.get("DISPLAY", ":0"))

    def run(self):
        try:
            self.tell("loading", progress=0)
            game = self.local.rom(self.rom)
            self.insert_card()
            args, env = self.command(game)
            self.proc = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.tell("playing")
            threading.Thread(target=self.watch, daemon=True).start()
            self.proc.wait()
            self.save()                          # the last of it
            if self.failed is None:
                self.out.unlink(missing_ok=True)
                self.tell("ended")
            else:                                # found again at the next start (recover)
                self.tell("ended", error="Sauvegarde impossible")
        except FileNotFoundError as e:
            print(f"game: {self.core}: not there: {e}", flush=True)
            self.tell("ended", error="Ce jeu n'est pas sur la console")
        except (OSError, zipfile.BadZipFile, zlib.error) as e:
            print(f"game: {self.core}: {e}", flush=True)
            self.tell("ended", error="Ce jeu ne peut pas démarrer sur la télé")
        finally:
            self.done = True
            for fd in self.fds.values():
                os.close(fd)
            self.fds = {}

    def playing(self):
        return self.state == "playing"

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
        if not isinstance(player, int) or button not in self.buttons:
            return
        with self.lock:
            # The left stick is said as the cross too: only a real cross goes.
            if button in CROSS and pressed and self.sticks.get(player):
                return
            down = self.down.setdefault(player, set())
            (down.add if pressed else down.discard)(button)
            name = self.buttons[button]
            held = any(self.buttons[b] == name for b in down)          # L1 and L2 are both L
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
        """Home: the game still behind the menu (its picture)."""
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
                print(f"game: {self.core}: pause: {e}", flush=True)
                self.proc.send_signal(signal.SIGCONT)
                return
            self.frames += 1
            self.tell("paused", has_state=False, save_failed=self.failed is not None, frame=f"/dock/game-frame?{self.frames}" if self.frame else "")

    def resume(self):
        with self.turn:
            if self.state != "paused":
                return
            self.frame = None
            self.window().show()
            self.proc.send_signal(signal.SIGCONT)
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
