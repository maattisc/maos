"""maOS on the Dock: the controllers linked to the Dock itself (docs/CONTROLLERS.md).

A DualShock paired with the Dock, a controller plugged into it: read here
(/dev/input), kept for maOS alone, and said in the very words the console uses
for its own (maosPad in the menus, maosAppPad and maosAppAxes in a game). So
every controller does the same everywhere, wherever it is linked. The
console's are the first players and the Dock's come after, until another
order is chosen (the Manettes app on the TV); it is remembered.

This is the only place that says who is player 1, 2, 3 or 4 on the TV: the
Manettes app, the games and the apps all read it, and no game counts or opens
controllers by itself. A controller is known by what it is (its address, its
id on the console), never by its place in a list.
"""
import array
import fcntl
import glob
import json
import os
import re
import select
import struct
import threading
import time

import saves

EVENT = struct.Struct("llHHi")
GRAB = 0x40044590                          # EVIOCGRAB
EV_KEY, EV_ABS = 1, 3
SONY, NINTENDO = 0x054C, 0x057E
KEYS = {0x130: "south", 0x131: "east", 0x133: "north", 0x134: "west", 0x136: "l1", 0x137: "r1",
        0x138: "l2", 0x139: "r2", 0x13A: "select", 0x13B: "start", 0x13C: "home", 0x13D: "l3", 0x13E: "r3",
        0x220: "up", 0x221: "down", 0x222: "left", 0x223: "right"}
WORDS = {"south": "ok", "east": "back", "start": "menu", "l1": "prev", "r1": "next"}   # Pads.menuWord
WAYS = ("up", "down", "left", "right")
FIRST, NEXT = 0.3, 0.09                    # a way held repeats, as on the console


def found():
    """The controllers here: {event path: (name, vendor, address)}."""
    out = {}
    try:
        with open("/proc/bus/input/devices", encoding="utf-8", errors="replace") as f:
            blocks = f.read().split("\n\n")
    except OSError:
        return out
    for b in blocks:
        h = re.search(r"^H: Handlers=.*$", b, re.M)
        if not h or not re.search(r"\bjs\d+", h.group(0)):
            continue
        event = re.search(r"\bevent\d+", h.group(0))
        name = re.search(r'^N: Name="(.*)"', b, re.M)
        vendor = re.search(r"Vendor=([0-9a-fA-F]+)", b)
        uniq = re.search(r"^U: Uniq=(\S*)", b, re.M)
        if event and name and "Motion Sensors" not in name.group(1):
            out["/dev/input/" + event.group(0)] = (name.group(1), int(vendor.group(1), 16) if vendor else 0,
                                                   uniq.group(1).upper() if uniq else "")
    return out


def battery(path):
    """(percent, charging) of a controller that says it, else (None, False)."""
    for d in glob.glob(f"/sys/class/input/{os.path.basename(path)}/device/device/power_supply/*"):
        try:
            with open(d + "/capacity", encoding="ascii") as f:
                level = int(f.read())
            with open(d + "/status", encoding="ascii") as f:
                return max(0, min(100, level)), f.read().strip() in ("Charging", "Full")
        except (OSError, ValueError):
            continue
    return None, False


def seated(seats, here, held, own=None):
    """Who sits where, the same rule as the console's (Seats.java). Held (a game
    is on): everyone keeps their seat, even away; a newcomer takes the first
    one that nobody here has. The console's own controller (the G8) is player
    1, and its seat is never taken."""
    if not held:
        return sorted(here, key=lambda i: i != own)
    seats = list(seats)
    for i in here:
        if i in seats:
            continue
        empty = next((n for n, s in enumerate(seats) if s not in here and s != own), None)
        if empty is None:
            seats.append(i)
        else:
            seats[empty] = i
    return seats


def numbered(where, names):
    """An id for each: two of the same name are told apart by their place."""
    return [f"{where} {n} {names[:i].count(n)}" for i, n in enumerate(names)]


def ranges(fd):
    """Each axis's (least, most)."""
    out = {}
    for a in range(0x12):
        buf = array.array("i", [0] * 6)
        try:
            fcntl.ioctl(fd, 0x80184540 + a, buf)          # EVIOCGABS
        except OSError:
            continue
        if buf[2] > buf[1]:
            out[a] = (buf[1], buf[2])
    return out


class Pad:
    """One controller: its buttons and sticks, as the console names them."""

    def __init__(self, fd, name, vendor, address, axes):
        self.fd, self.name, self.address, self.ranges = fd, name, address, axes
        self.keys = dict(KEYS)
        if vendor not in (SONY, NINTENDO):               # Xbox and most: X at the left, Y at the top
            self.keys[0x133], self.keys[0x134] = "west", "north"
        if 9 in axes and 10 in axes:                     # the gas and the brake: Bluetooth Xbox pads
            self.right, self.triggers = (2, 5), (10, 9)
        elif 3 in axes and 4 in axes:
            self.right, self.triggers = (3, 4), (2, 5)
        else:
            self.right, self.triggers = (2, 5), (None, None)
        self.raw = {}
        self.down = set()                                # its buttons, and the triggers pulled
        self.told = set()                                # what the game was told is down
        self.axes = self.sent = (0,) * 6
        self.way, self.again = None, 0.0

    def stick(self, a):
        if a not in self.ranges or a not in self.raw:
            return 0
        lo, hi = self.ranges[a]
        v = round((self.raw[a] - lo) * 200 / (hi - lo)) - 100
        return 0 if abs(v) < 4 else v

    def trigger(self, a):
        if a not in self.ranges or a not in self.raw:
            return 0
        lo, hi = self.ranges[a]
        v = round((self.raw[a] - lo) * 100 / (hi - lo))
        return 0 if v < 4 else v

    def take(self, data):
        """Raw events in; the buttons just pressed out, in order."""
        pressed = []
        for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
            _, _, kind, code, value = EVENT.unpack_from(data, i)
            if kind == EV_KEY and code in self.keys and value != 2:
                b = self.keys[code]
                if value:
                    self.down.add(b)
                    pressed.append(b)
                else:
                    self.down.discard(b)
            elif kind == EV_ABS:
                self.raw[code] = value
        self.axes = (self.stick(0), self.stick(1), self.stick(self.right[0]), self.stick(self.right[1]),
                     self.trigger(self.triggers[0]), self.trigger(self.triggers[1]))
        return pressed

    def cross(self):
        x, y = self.raw.get(0x10, 0), self.raw.get(0x11, 0)
        out = {w for w in WAYS if w in self.down}
        if x:
            out.add("left" if x < 0 else "right")
        if y:
            out.add("up" if y < 0 else "down")
        return out

    def held(self):
        """All that is down for a game: the left stick is also the cross, a pulled trigger its button."""
        x, y = self.axes[0], self.axes[1]
        out = (self.down - {"home"}) | self.cross()
        for on, w in ((x < -50, "left"), (x > 50, "right"), (y < -50, "up"), (y > 50, "down"),
                      (self.axes[4] > 50, "l2"), (self.axes[5] > 50, "r2")):
            if on:
                out.add(w)
        return out

    def menu_way(self):
        """The way in the menus: the cross, else the stick (Pads.Repeater.way)."""
        for w in WAYS:
            if w in self.cross():
                return w
        x, y = self.axes[0], self.axes[1]
        along = {"up": -y, "down": y, "left": -x, "right": x}.get(self.way, 0)
        across = abs(x) if self.way in ("up", "down") else abs(y)
        if self.way and along > 35 and across < along + 20:
            return self.way
        if max(abs(x), abs(y)) < 55:
            return None
        if abs(y) > abs(x):
            return "up" if y < 0 else "down"
        return "left" if x < 0 else "right"


class Pads:
    def __init__(self, dock):
        self.dock = dock
        self.pads = {}                     # by event path, in the order they came
        self.console = {}                  # the console's, by id: {id: name}, in its order
        self.console_own = None            # the one the console wears (the G8), by id
        self.seats = []                    # the players, by id: player 1 first
        self.wanted = self.remembered()    # the order chosen, even of those away
        self.lock = threading.RLock()
        self.gaming = False
        self.said_seats = None             # as last written in the journal

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()

    # ------------------------------------------------- The players' order ----
    @staticmethod
    def remembered():
        try:
            got = json.loads((saves.HOME / "players.json").read_text(encoding="utf-8"))
            return [i for i in got if isinstance(i, str)] if isinstance(got, list) else []
        except (OSError, ValueError):
            return []

    def own(self):
        """The Dock's own: [(id, path, pad)]; by its address, else by its name."""
        pads = list(self.pads.items())
        by_name = numbered("dock", [p.name for _, p in pads])
        return [("dock " + p.address if p.address else i, path, p) for i, (path, p) in zip(by_name, pads, strict=True)]

    def here(self):
        return ["console " + i for i in self.console] + [i for i, _, _ in self.own()]

    def held(self):
        """A game, or an app that took the controller, is on: nobody changes seats."""
        game = self.dock.game
        return bool(game and not game.done) or self.dock.app_pad == "game"

    def settle(self):
        """Who sits where, now."""
        with self.lock:
            rank = {i: n for n, i in enumerate(self.wanted)}
            here = sorted(self.here(), key=lambda i: rank.get(i, len(rank)))
            self.seats = seated(self.seats, here, self.held(), self.console_own)
            said = [(i.split(" ")[0] if i in here else "away") for i in self.seats]
        if said != self.said_seats:                      # for the journal: no name, no address
            self.said_seats = said
            print("players: " + (", ".join(f"{n} {w}" for n, w in enumerate(said, 1)) or "none"), flush=True)

    def count(self, pads):
        """The console's controllers, as it lists them: [{"id", "name", "own"}]."""
        with self.lock:
            for p in pads:
                if isinstance(p, dict) and p.get("id") and p.get("own"):
                    self.console_own = "console " + str(p["id"])
            self.console = {str(p["id"]): str(p.get("name") or "Manette") for p in pads if isinstance(p, dict) and p.get("id")}
        self.settle()

    def seat(self, i):
        """0 to 3, or None: no player's (away, or a fifth one)."""
        with self.lock:
            at = self.seats.index(i) if i in self.seats else 4
        return at if at < 4 else None

    def from_console(self, name, args):
        """One of the console's events, its controller's id as the player seated
        here; None: nobody's. A button from one not listed yet proves it is there."""
        if name not in ("maosAppPad", "maosAppAxes"):
            return args
        if not args or not isinstance(args[0], str) or not args[0]:
            return None
        if args[0] not in self.console:
            with self.lock:
                self.console = {**self.console, args[0]: "Manette"}
            self.settle()
            self.dock.count_pads()                       # its name
        at = self.seat("console " + args[0])
        return None if at is None else [at, *args[1:]]

    def players(self):
        """Everyone, player 1 first: [{"id", "name", "where", "player", "battery"?, "charging"?}]."""
        self.settle()
        out = [{"id": "console " + i, "name": n, "where": "console"} for i, n in self.console.items()]
        for i, path, p in self.own():
            level, charging = battery(path)
            out.append({"id": i, "name": p.name, "where": "dock", **({} if level is None else {"battery": level, "charging": charging})})
        for o in out:
            at = self.seat(o["id"])
            o["own"] = o["id"] == self.console_own
            o["player"] = 0 if at is None else at + 1     # 0: a fifth one, nobody's
        with self.lock:
            return sorted((o for o in out if o["id"] in self.seats), key=lambda o: self.seats.index(o["id"]))

    def move(self, i):
        """One place up: it changes places with the player before. Not during a
        game, nor with the console's own."""
        with self.lock:
            if self.held() or i not in self.seats[1:]:
                return False
            at = self.seats.index(i)
            if self.seats[at - 1] == self.console_own:
                return False
            order = list(self.seats)
            order[at - 1], order[at] = order[at], order[at - 1]
            self.wanted = (order + [w for w in self.wanted if w not in order])[:20]
            self.seats = order
        self.remember()
        return True

    def forget(self, address):
        """Unpaired: its place goes too."""
        with self.lock:
            self.wanted = [w for w in self.wanted if w != "dock " + address.upper()]
        self.remember()

    def remember(self):
        try:
            saves.HOME.mkdir(parents=True, exist_ok=True)
            new = saves.HOME / "players.json.new"
            new.write_text(json.dumps(self.wanted), encoding="utf-8")
            os.replace(new, saves.HOME / "players.json")
        except OSError as e:
            print(f"controllers: the order is not kept: {e}", flush=True)

    def loop(self):
        looked = 0.0
        while True:
            now = time.monotonic()
            if now - looked > 2:
                looked = now
                self.look()
                self.settle()
            due = [p.again for p in self.pads.values() if p.way and not self.gaming]
            wait = max(0.0, min([looked + 2] + due) - now)
            by_fd = {p.fd: (path, p) for path, p in self.pads.items()}
            try:
                ready = select.select(list(by_fd), [], [], wait)[0]
            except (OSError, ValueError):
                ready = list(by_fd)
            for fd in ready:
                path, p = by_fd[fd]
                try:
                    data = os.read(fd, EVENT.size * 64)
                except BlockingIOError:
                    continue
                except OSError:                          # switched off, out of reach
                    self.gone(path)
                    continue
                self.said(p, p.take(data))
            self.repeat()

    def look(self):
        for path, (name, vendor, address) in found().items():
            if path in self.pads:
                continue
            try:
                fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue                                 # not ours to read (yet)
            try:
                fcntl.ioctl(fd, GRAB, 1)                 # for maOS alone: no app sees it twice
            except OSError:
                os.close(fd)
                continue
            self.pads[path] = Pad(fd, name, vendor, address, ranges(fd))
            self.settle()
            print("controller: one more", flush=True)
            self.tell("connected", name)

    def gone(self, path):
        p = self.pads[path]
        p.down, p.raw, p.axes = set(), {}, (0,) * 6
        self.said(p, [])                                 # nothing stays pushed
        del self.pads[path]
        os.close(p.fd)
        self.settle()
        print("controller: one less", flush=True)
        self.tell("disconnected", p.name)

    def tell(self, state, name):
        self.dock.to_pages("maosControllerEvent", [json.dumps({"state": state, "name": name})])

    def player(self, p):
        return next((self.seat(i) for i, _, q in self.own() if q is p), None)

    def said(self, p, pressed):
        self.gaming = self.dock.in_game()
        if "home" in pressed:
            self.dock.console_event("maosPad", ["home"])
            return
        if self.gaming:
            player, held = self.player(p), p.held()
            if player is None:
                return
            if p.axes != p.sent:
                p.sent = p.axes
                self.dock.console_event("maosAppAxes", [player, *p.axes])
            for b in sorted(p.told - held):
                self.dock.console_event("maosAppPad", [player, b, False])
            for b in sorted(held - p.told):
                self.dock.console_event("maosAppPad", [player, b, True])
            p.told, p.way = held, None
            return
        p.told, p.sent = set(), None
        for b in pressed:
            if b in WORDS:
                self.dock.console_event("maosPad", [WORDS[b]])
        way = p.menu_way()
        if way != p.way:
            p.way, p.again = way, time.monotonic() + FIRST
            if way:
                self.dock.console_event("maosPad", [way])

    def repeat(self):
        now = time.monotonic()
        for p in list(self.pads.values()):
            if p.way and now >= p.again:
                if self.dock.in_game():
                    p.way = None
                    continue
                p.again = now + NEXT
                self.dock.console_event("maosPad", [p.way])
