"""maOS on the Kubb: another program's window put away and brought back, and its
picture, for the pause menu over it (dolphin.py). Plain Xlib: nothing to install."""
import ctypes
import struct

VIEWABLE, ZPIXMAP = 2, 2


class Attributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border", ctypes.c_int), ("depth", ctypes.c_int), ("visual", ctypes.c_void_p),
                ("root", ctypes.c_ulong), ("cls", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing", ctypes.c_int), ("planes", ctypes.c_ulong),
                ("pixel", ctypes.c_ulong), ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong),
                ("installed", ctypes.c_int), ("map_state", ctypes.c_int), ("masks", ctypes.c_long * 3),
                ("override", ctypes.c_int), ("screen", ctypes.c_void_p)]


class Image(ctypes.Structure):
    _fields_ = [("width", ctypes.c_int), ("height", ctypes.c_int), ("xoffset", ctypes.c_int),
                ("format", ctypes.c_int), ("data", ctypes.c_void_p), ("byte_order", ctypes.c_int),
                ("unit", ctypes.c_int), ("bit_order", ctypes.c_int), ("pad", ctypes.c_int),
                ("depth", ctypes.c_int), ("line", ctypes.c_int), ("bits", ctypes.c_int)]


ERROR = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
_quiet = ERROR(lambda *_: 0)               # a window gone meanwhile: never the end of this shell


class Windows:
    """The windows of one process; of all of them, without one."""

    def __init__(self, pid, display):
        x = self.x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XSetErrorHandler.argtypes = [ERROR]
        x.XSetErrorHandler(_quiet)
        d = x.XOpenDisplay(display.encode())
        if not d:
            raise OSError("no X display")
        self.d, self.pid = ctypes.c_void_p(d), pid
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XInternAtom.restype = ctypes.c_ulong
        x.XGetImage.restype = ctypes.POINTER(Image)
        x.XGetImage.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint,
                                ctypes.c_uint, ctypes.c_ulong, ctypes.c_int]
        self.root = x.XDefaultRootWindow(self.d)
        self.pid_atom = x.XInternAtom(self.d, b"_NET_WM_PID", 0)
        self.hidden = []

    def owner(self, w):
        kind, form, n, left = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong()
        data = ctypes.POINTER(ctypes.c_ulong)()
        self.x.XGetWindowProperty(self.d, ctypes.c_ulong(w), ctypes.c_ulong(self.pid_atom), ctypes.c_long(0),
                                  ctypes.c_long(1), 0, ctypes.c_ulong(0), ctypes.byref(kind), ctypes.byref(form),
                                  ctypes.byref(n), ctypes.byref(left), ctypes.byref(data))
        pid = data[0] & 0xFFFFFFFF if n.value and data else 0
        if data:
            self.x.XFree(data)
        return pid

    def shown(self):
        """Its windows on the screen: [(window, width, height)], the lowest first."""
        root, parent, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
        kids = ctypes.POINTER(ctypes.c_ulong)()
        self.x.XQueryTree(self.d, ctypes.c_ulong(self.root), ctypes.byref(root), ctypes.byref(parent),
                          ctypes.byref(kids), ctypes.byref(n))
        out = []
        for w in [kids[i] for i in range(n.value)]:
            a = Attributes()
            if self.x.XGetWindowAttributes(self.d, ctypes.c_ulong(w), ctypes.byref(a)) and a.map_state == VIEWABLE \
                    and a.width > 100 and self.pid in (None, self.owner(w)):
                out.append((w, a.width, a.height))
        if kids:
            self.x.XFree(kids)
        return out

    def picture(self):
        """What its biggest window shows, as a BMP; None when X cannot say."""
        big = max(self.shown(), key=lambda s: s[1] * s[2], default=None)
        if not big:
            return None
        w, width, height = big
        got = self.x.XGetImage(self.d, w, 0, 0, width, height, 0xFFFFFFFF, ZPIXMAP)
        if not got:
            return None
        i = got.contents
        body = ctypes.string_at(i.data, i.line * height) if i.bits == 32 and i.line == width * 4 else b""
        self.x.XDestroyImage(got)
        if not body or not any(body[c::4003] .strip(b"\0\xff") for c in (0, 1, 2)):
            return None                                  # all black: the picture is not there
        head = struct.pack("<2sIHHI", b"BM", 54 + len(body), 0, 0, 54)
        return head + struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, len(body), 0, 0, 0, 0) + body

    def hide(self):
        self.hidden = [w for w, _, _ in self.shown()]
        for w in self.hidden:
            self.x.XWithdrawWindow(self.d, ctypes.c_ulong(w), 0)
        self.x.XSync(self.d, 0)
        return bool(self.hidden)

    def show(self):
        for w in self.hidden:
            self.x.XMapRaised(self.d, ctypes.c_ulong(w))
        self.x.XSync(self.d, 0)
        self.hidden = []

    def close(self):
        self.x.XCloseDisplay(self.d)
