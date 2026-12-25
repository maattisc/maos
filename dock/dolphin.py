"""maOS on the Dock: a GameCube game on the TV, in Dolphin (docs/DOCKED.md, "GameCube").

A trial: started by hand on the Dock (SIGUSR1 to maos-dock), with the game
whose path is in ~/dock/gamecube (its name on the second line). Every
controller comes to Dolphin by a named pipe (its "Pipe" input), the console's
and the Dock's own (pads.py) alike: the buttons as for the other games, and the
sticks and triggers as far as they are pushed (maosAppAxes). Home is the TV's
pause menu: Dolphin is stopped where it is and its window put away
(xwindow.py), as it has no way to be told so from outside.
"""
import json
import os
import pathlib
import signal
import subprocess
import threading
import time

import xwindow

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
def axis(v):
    """-100..100, as the console says it, to the pipe's 0..1 (0.5: the middle)."""
    return f"{0.5 + max(-100, min(100, int(v))) / 200:.3f}"


class Dolphin:
    """The same face as maos-dock's Game: playing, pad, axes, pause, stop, menu."""

    def __init__(self, dock, console, game, name, players):
        self.dock, self.console, self.game = dock, console, pathlib.Path(game)
        self.name = name
        self.players = max(1, min(PADS, players))
        self.user = pathlib.Path.home() / ".local/share/maos-dolphin"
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
        return [6 if i < self.players else 0 for i in range(PADS)]    # a controller in the port, or none

    def tell(self, state, **more):
        self.state = state
        print(f"game: dolphin {state}", flush=True)
        self.last = json.dumps(dict(state=state, name=self.name, can_save=False, **more))
        self.dock.to_pages("maosDockGame", [self.last])

    def run(self):
        try:
            self.tell("loading", progress=0)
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
            self.pad_mode("game")
            self.tell("playing")
            self.proc.wait()
            self.tell("ended")
        except OSError as e:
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
        if not 0 <= player < self.players or self.done:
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
        for player in range(self.players):
            for b in list(self.down.get(player, ())):
                self.pad(player, b, False)
            self.axes(player, 0, 0, 0, 0, 0, 0)

    def window(self):
        if self.windows is None:
            self.windows = xwindow.Windows(self.proc.pid, os.environ.get("DISPLAY", ":0"))
        return self.windows

    def pause(self):
        """Home: as on the console, the game still behind the menu (its picture)."""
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
        """The console is there again: its buttons to the game."""
        self.console = console
        if self.playing():
            self.pad_mode("game")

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
