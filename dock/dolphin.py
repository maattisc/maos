"""maOS on the Dock: a GameCube game on the TV, in Dolphin (docs/DOCKED.md, "GameCube").

A trial: started by hand on the Dock (SIGUSR1 to maos-dock), with the game
whose path is in ~/dock/gamecube. The console's controllers are Dolphin's
first ones, by named pipes (its "Pipe" input): the buttons as for the other
games, and the sticks and triggers as far as they are pushed (maosAppAxes).
Controllers linked to the Dock itself (a DualShock 4 by Bluetooth) come next.
"""
import os
import pathlib
import subprocess
import threading
import time

DOLPHIN = "/usr/games/dolphin-emu"               # Debian's place, not in a service's PATH
PADS = 4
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
DUALSHOCK = """Device = evdev/%d/Wireless Controller
Buttons/A = SOUTH
Buttons/B = WEST
Buttons/X = EAST
Buttons/Y = NORTH
Buttons/Z = TR
Buttons/Start = START
Main Stick/Up = `Axis 1-`
Main Stick/Down = `Axis 1+`
Main Stick/Left = `Axis 0-`
Main Stick/Right = `Axis 0+`
Main Stick/Dead Zone = 8.
C-Stick/Up = `Axis 4-`
C-Stick/Down = `Axis 4+`
C-Stick/Left = `Axis 3-`
C-Stick/Right = `Axis 3+`
Triggers/L = TL2 | TL
Triggers/R = TR2
D-Pad/Up = `Axis 7-`
D-Pad/Down = `Axis 7+`
D-Pad/Left = `Axis 6-`
D-Pad/Right = `Axis 6+`
"""


def axis(v):
    """-100..100, as the console says it, to the pipe's 0..1 (0.5: the middle)."""
    return f"{0.5 + max(-100, min(100, int(v))) / 200:.3f}"


class Dolphin:
    """The same face as maos-dock's Game: playing, pad, axes, pause, stop, menu."""

    def __init__(self, dock, console, game, consoles=1):
        self.dock, self.console, self.game = dock, console, pathlib.Path(game)
        self.user = pathlib.Path.home() / ".local/share/maos-dolphin"
        self.consoles = consoles                 # the console's controllers; the Dock's own follow
        self.fds = {}
        self.down = {}                           # per player: the buttons held, by maOS's names
        self.sticks = {}                         # per player: the left stick away from its middle
        self.lock = threading.Lock()
        self.proc = None
        self.done = False
        self.home = 0.0
        self.frame = None

    def setup(self):
        pipes = self.user / "Pipes"
        pipes.mkdir(parents=True, exist_ok=True)
        (self.user / "Config").mkdir(exist_ok=True)
        ini, kinds = "", []
        for i in range(PADS):
            ini += f"[GCPad{i + 1}]\n"
            if i < self.consoles:
                p = pipes / f"maos{i + 1}"
                if not p.is_fifo():
                    p.unlink(missing_ok=True)
                    os.mkfifo(p, 0o600)
                ini += PIPE % (i + 1)
            else:
                ini += DUALSHOCK % (i - self.consoles)
            # A controller in the port: the console's, and those linked to the Dock now.
            kinds.append(6 if i < self.consoles + dualshocks() else 0)
        (self.user / "Config/GCPadNew.ini").write_text(ini)
        return kinds

    def run(self):
        try:
            kinds = self.setup()
            args = [DOLPHIN, "-b", "-u", str(self.user), "-e", str(self.game), "-v", "Vulkan"]
            for k, v in (("Dolphin.Analytics.PermissionAsked", True), ("Dolphin.Analytics.Enabled", False),
                         ("Dolphin.Display.Fullscreen", True), ("Dolphin.Interface.ConfirmStop", False),
                         ("Dolphin.Input.BackgroundInput", True), ("GFX.Settings.InternalResolution", 3),
                         ("GFX.Settings.ShaderCompilationMode", 2),
                         *((f"Dolphin.Core.SIDevice{i}", k) for i, k in enumerate(kinds))):
                args += ["-C", f"{k}={v}"]
            env = dict(os.environ, QT_QPA_PLATFORM="xcb", DISPLAY=os.environ.get("DISPLAY", ":0"))
            self.proc = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            print(f"game: dolphin playing, {kinds.count(6)} controllers", flush=True)
            self.pad_mode("game")
            self.proc.wait()
            print("game: dolphin ended", flush=True)
        except OSError as e:
            print(f"game: dolphin: {e}", flush=True)
        finally:
            self.done = True
            for fd in self.fds.values():
                os.close(fd)
            self.fds = {}
            self.pad_mode("")

    def playing(self):
        return self.proc is not None and not self.done

    def pad_mode(self, mode):
        try:
            if self.console:
                self.console.send({"t": "pad", "mode": mode})
        except OSError:
            pass

    def write(self, player, line):
        """One line to a controller's pipe; Dolphin not reading (yet): dropped."""
        if player >= self.consoles or self.done:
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
        """The console left: nothing stays pushed."""
        for player in range(self.consoles):
            for b in list(self.down.get(player, ())):
                self.pad(player, b, False)
            self.axes(player, 0, 0, 0, 0, 0, 0)

    def pause(self):
        """Home, twice within 1.5 s: the end (no pause menu over Dolphin yet)."""
        now = time.monotonic()
        if now - self.home < 1.5:
            self.stop()
        self.home = now

    def back(self, console):
        """The console is there again: its buttons to the game."""
        self.console = console
        self.pad_mode("game")

    def menu(self, action):
        return False

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


def dualshocks():
    """The DualShock 4 linked to the Dock itself."""
    try:
        text = pathlib.Path("/proc/bus/input/devices").read_text()
    except OSError:
        return 0
    return text.count('Name="Wireless Controller"\n')
