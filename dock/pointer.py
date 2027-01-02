"""maOS on the Kubb: a mouse and a few keys of its own, for a program that only
knows those (internet.py). Said to the display (cage) in Wayland's own words,
over its socket: nothing to install, and no right to ask for."""
import ctypes
import os
import socket
import struct
import threading
import time

LEFT = 0x110                               # BTN_LEFT
KEYS = {"enter": 28, "up": 103, "left": 105, "right": 106, "down": 108, "none": 240}          # Linux's numbers
DISPLAY, REGISTRY = 1, 2
POINTERS, KEYBOARDS = b"zwlr_virtual_pointer_manager_v1", b"zwp_virtual_keyboard_manager_v1"
SEAT = b"wl_seat"


def keymap():
    """A plain keyboard, as xkbcommon writes it (cage has it too)."""
    x = ctypes.CDLL("libxkbcommon.so.0")
    for f in ("xkb_context_new", "xkb_keymap_new_from_names", "xkb_keymap_get_as_string"):
        getattr(x, f).restype = ctypes.c_void_p
    context = ctypes.c_void_p(x.xkb_context_new(0))
    names = (ctypes.c_char_p * 5)(b"evdev", b"pc105", b"us", None, None)
    got = x.xkb_keymap_new_from_names(context, names, 0)
    if not got:
        raise OSError("no keymap")
    return ctypes.string_at(x.xkb_keymap_get_as_string(ctypes.c_void_p(got), 1)) + b"\0"


def text(s):
    s += b"\0"
    return struct.pack("<I", len(s)) + s + b"\0" * (-len(s) % 4)


class Pointer:
    def __init__(self, display=None):
        self.lock = threading.Lock()
        self.last = DISPLAY
        name = display or os.environ.get("WAYLAND_DISPLAY") or "wayland-0"
        self.s = socket.socket(socket.AF_UNIX)
        try:
            self.s.settimeout(3)
            self.s.connect(os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", name))
            self.open()
            self.s.settimeout(0)
        except (OSError, struct.error):
            self.s.close()
            raise

    def new(self):
        self.last += 1
        return self.last

    def say(self, target, what, body=b"", files=()):
        data = struct.pack("<IHH", target, what, 8 + len(body)) + body
        if files:
            socket.send_fds(self.s, [data], files)
        else:
            self.s.sendall(data)

    def open(self):
        here = self.offered()
        missing = [n for n in (SEAT, POINTERS, KEYBOARDS) if n not in here]
        if missing:
            raise OSError("the display has no " + missing[0].decode())
        seat, pointers, keyboards = (self.bind(here, n) for n in (SEAT, POINTERS, KEYBOARDS))
        self.mouse, self.keys = self.new(), self.new()
        self.say(pointers, 0, struct.pack("<II", seat, self.mouse))
        self.say(keyboards, 0, struct.pack("<II", seat, self.keys))
        data = keymap()
        fd = os.memfd_create("keymap")
        try:
            os.write(fd, data)
            self.say(self.keys, 0, struct.pack("<II", 1, len(data)), [fd])
        finally:
            os.close(fd)

    def offered(self):
        """What the display offers: {interface: its number}."""
        self.say(DISPLAY, 1, struct.pack("<I", self.new()))
        done = self.new()
        self.say(DISPLAY, 0, struct.pack("<I", done))
        here, buf = {}, b""
        while True:
            got = self.s.recv(65536)
            if not got:
                raise OSError("the display is gone")
            buf += got
            while len(buf) >= 8:
                who, what, size = struct.unpack_from("<IHH", buf)
                if len(buf) < size:
                    break
                body, buf = buf[8:size], buf[size:]
                if who == done:
                    return here
                if who == REGISTRY and what == 0:
                    number, n = struct.unpack_from("<II", body)
                    here[body[8:7 + n]] = number

    def bind(self, here, name):
        i = self.new()
        self.say(REGISTRY, 0, struct.pack("<I", here[name]) + text(name) + struct.pack("<II", 1, i))
        return i

    def send(self, *said):
        """[(target, what, body)], at once. What the display answers is read and left; gone: OSError."""
        with self.lock:
            try:
                while self.s.recv(65536):
                    pass
                raise OSError("the display is gone")
            except BlockingIOError:
                pass
            self.s.sendall(b"".join(struct.pack("<IHH", t, w, 8 + len(b)) + b for t, w, b in said))

    @staticmethod
    def now():
        return int(time.monotonic() * 1000) & 0xFFFFFFFF

    def move(self, x, y):
        self.send((self.mouse, 0, struct.pack("<Iii", self.now(), round(x * 256), round(y * 256))), (self.mouse, 4, b""))

    def place(self, x, y):
        """Somewhere on the screen, each from 0 to 1."""
        self.send((self.mouse, 1, struct.pack("<IIIII", self.now(), round(x * 10000), round(y * 10000), 10000, 10000)),
                  (self.mouse, 4, b""))

    def button(self, down, which=LEFT):
        self.send((self.mouse, 2, struct.pack("<III", self.now(), which, 1 if down else 0)), (self.mouse, 4, b""))

    def scroll(self, x, y):
        # One way at a time, each with its source after it: the display gives the source to the way said
        # last only, and stops (wlroots 0.18, an assertion) when two ways come together from two sources.
        t, said = self.now(), []
        for axis, v in ((0, y), (1, x)):
            if v:
                said += [(self.mouse, 3, struct.pack("<IIi", t, axis, round(v * 256))),
                         (self.mouse, 5, struct.pack("<I", 2)), (self.mouse, 4, b"")]          # 2: continuous
        if said:
            self.send(*said)

    def key(self, name, down):
        self.send((self.keys, 1, struct.pack("<III", self.now(), KEYS[name], 1 if down else 0)))

    def press(self, name):
        self.key(name, True)
        self.key(name, False)

    def close(self):
        self.s.close()


_kept, _turn = None, threading.Lock()


def kept():
    """This shell's own, plugged in once: when it is unplugged the display has no keyboard left, and YouTube
    stops as it opens (a keyboard without its keys' map); the mouse's arrow comes back too."""
    global _kept
    with _turn:
        if _kept:
            try:
                _kept.place(.98, .98)
                return _kept
            except OSError:                   # the display started again
                _kept.close()
                _kept = None
        _kept = Pointer()
        _kept.place(.98, .98)
        return _kept


def here():
    """The display's keyboard is ours, before a program opens: another one unplugged would leave it none."""
    try:
        kept().press("none")
    except (OSError, struct.error):
        pass                                  # no display here


def aside():
    """The mouse out of the way, over maOS's page, which shows none (ui/js/core.js) but is asked only when it
    moves: the display shows its arrow again when a program ends or a controller (a touchpad) comes."""
    try:
        p = kept()
        time.sleep(.3)
        p.place(.999, .999)
    except (OSError, struct.error):
        pass                                  # no display here
