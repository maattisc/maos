#!/usr/bin/env python3
"""maOS on the Kubb: the games' player (docs/KUBB.md, "Games").

Its own small libretro frontend, the counterpart of LibretroDroid on the
portable console: the same pinned cores (tools/cores/cores.json, x86-64 builds),
the same saves (the game's SRAM as .srm, the pause menu's state as .state,
byte for byte the same), the same buttons. Python 3 standard library
and the system's SDL2 (libsdl2-2.0-0), through ctypes. A core that draws with
OpenGL (the N64's) has it out of sight, each picture then shown as the others'.

  python3 dock/maos-play.py --core fceumm_libretro.so --game game.nes \\
      [--save game.srm] [--state game.state] [--window] [--frames N --shot out.ppm]

The shell (maos-dock.py) starts it and talks to it, one line each:
  in:   pad <player 0-3> <button> <1|0>   a controller's (AppPad's names)
        axes <player 0-3> <lx> <ly> <rx> <ry>   its sticks, -100 to 100
        pause | resume                    the pause menu (maOS's page)
        save-state | load-state           --state
        save                              the SRAM to --save now
        hide | show                       the window (maOS's page in front)
        frame <path>                      the picture now, as BMP (behind the pause menu)
        notice saved | failed             the pill over the game: the console has the save, or not
        quit                              the SRAM saved, then gone
  out:  ready <width>x<height> <fps>
        saved [new]                       the SRAM is in --save; new: the player just saved in the game
        state-saved | state-failed | state-loaded | state-missing
        pause                             asked from the keyboard (Escape)
        quit
The Kubb's keyboard also plays (player 0). Controllers never reach it by
themselves: who is which player is maOS's to say (pads.py).
"""
import argparse
import ctypes
import ctypes.util
import os
import pathlib
import queue
import sys
import threading
import time
import zlib
from ctypes import (CFUNCTYPE, POINTER, Structure, byref, c_bool, c_char_p, c_double, c_float, c_int, c_int16,
                    c_size_t, c_uint, c_uint8, c_uint32, c_void_p)

# ---------------------------------------------------------------- libretro ----

ENV_SET_MESSAGE = 6
ENV_SHUTDOWN = 7
ENV_GET_SYSTEM_DIRECTORY = 9
ENV_SET_PIXEL_FORMAT = 10
ENV_SET_INPUT_DESCRIPTORS = 11
ENV_SET_HW_RENDER = 14
ENV_GET_VARIABLE = 15
ENV_SET_VARIABLES = 16
ENV_GET_VARIABLE_UPDATE = 17
ENV_GET_CAN_DUPE = 3
ENV_GET_LOG_INTERFACE = 27
ENV_GET_SAVE_DIRECTORY = 31
ENV_SET_SYSTEM_AV_INFO = 32
ENV_SET_GEOMETRY = 37
ENV_GET_AUDIO_VIDEO_ENABLE = 47
ENV_GET_INPUT_BITMASKS = 51
ENV_GET_CORE_OPTIONS_VERSION = 52
ENV_GET_FASTFORWARDING = 64
EXPERIMENTAL = 0x10000

DEVICE_JOYPAD, DEVICE_ANALOG = 1, 5
ID_JOYPAD_MASK = 256
MEMORY_SAVE_RAM = 0
HW_FRAME = (1 << 64) - 1                 # RETRO_HW_FRAME_BUFFER_VALID: drawn with OpenGL

# The console's buttons (AppPad, Pads.appButton) to libretro's, by position
# as on the portable one (Pads.retroKey): the bottom one is B, the right one A.
BUTTONS = {"south": 0, "west": 1, "select": 2, "start": 3, "up": 4, "down": 5, "left": 6, "right": 7,
           "east": 8, "north": 9, "l1": 10, "r1": 11, "l2": 12, "r2": 13, "l3": 14, "r3": 15}


# What maOS sets otherwise than the core does by itself.
OPTIONS = {"mupen64plus_next": {b"mupen64plus-43screensize": b"1440x1080"}}


class SystemInfo(Structure):
    _fields_ = [("library_name", c_char_p), ("library_version", c_char_p), ("valid_extensions", c_char_p),
                ("need_fullpath", c_bool), ("block_extract", c_bool)]


class Geometry(Structure):
    _fields_ = [("base_width", c_uint), ("base_height", c_uint), ("max_width", c_uint), ("max_height", c_uint),
                ("aspect_ratio", c_float)]


class Timing(Structure):
    _fields_ = [("fps", c_double), ("sample_rate", c_double)]


class AvInfo(Structure):
    _fields_ = [("geometry", Geometry), ("timing", Timing)]


class GameInfo(Structure):
    _fields_ = [("path", c_char_p), ("data", c_void_p), ("size", c_size_t), ("meta", c_char_p)]


class Variable(Structure):
    _fields_ = [("key", c_char_p), ("value", c_char_p)]


PROC = CFUNCTYPE(None)
FRAMEBUFFER = CFUNCTYPE(c_size_t)
ADDRESS = CFUNCTYPE(c_void_p, c_char_p)
LOG = CFUNCTYPE(None, c_int, c_char_p)          # what follows (printf's) is left out


class HwRender(Structure):
    _fields_ = [("context_type", c_int), ("context_reset", PROC), ("get_current_framebuffer", FRAMEBUFFER),
                ("get_proc_address", ADDRESS), ("depth", c_bool), ("stencil", c_bool), ("bottom_left_origin", c_bool),
                ("version_major", c_uint), ("version_minor", c_uint), ("cache_context", c_bool),
                ("context_destroy", PROC), ("debug_context", c_bool)]


ENVIRONMENT = CFUNCTYPE(c_bool, c_uint, c_void_p)
VIDEO = CFUNCTYPE(None, c_void_p, c_uint, c_uint, c_size_t)
SAMPLE = CFUNCTYPE(None, c_int16, c_int16)
BATCH = CFUNCTYPE(c_size_t, POINTER(c_int16), c_size_t)
POLL = CFUNCTYPE(None)
STATE = CFUNCTYPE(c_int16, c_uint, c_uint, c_uint, c_uint)

# --------------------------------------------------------------------- SDL ----

SDL_INIT_VIDEO, SDL_INIT_AUDIO = 0x20, 0x10
SDL_WINDOW_FULLSCREEN_DESKTOP = 0x1001
SDL_WINDOWPOS_CENTERED = 0x2FFF0000
SDL_WINDOW_HIDDEN_OPENGL = 0x0A
SDL_GL_MAJOR, SDL_GL_MINOR, SDL_GL_PROFILE = 17, 18, 21
SDL_TEXTUREACCESS_STREAMING = 1
SDL_QUIT, SDL_KEYDOWN, SDL_KEYUP = 0x100, 0x300, 0x301
AUDIO_S16 = 0x8010
# libretro's pixel formats as SDL's: 0RGB1555, XRGB8888, RGB565.
PIXELS = {0: (0x15131002, 2), 1: (0x16161804, 4), 2: (0x15151002, 2)}
KEYS = {ord("z"): "south", ord("x"): "east", ord("a"): "west", ord("s"): "north", ord("q"): "l1", ord("w"): "r1",
        13: "start", 0x400000E5: "select", 0x4000004F: "right", 0x40000050: "left", 0x40000051: "down",
        0x40000052: "up"}
PIXELS_RGBA = 0x16762004             # bytes R, G, B, A
LOOK_S = 2                           # the game's own save, looked at that often
KEEP_LOOKS = 15                      # written at least every 15 looks while it changes
NOTICE_S, FADE_S, NOTICE_GAP_S = 2.4, 0.2, 120
KEY_PAUSE = 27                       # Escape


class Rect(Structure):
    _fields_ = [("x", c_int), ("y", c_int), ("w", c_int), ("h", c_int)]


class AudioSpec(Structure):
    _fields_ = [("freq", c_int), ("format", ctypes.c_uint16), ("channels", c_uint8), ("silence", c_uint8),
                ("samples", ctypes.c_uint16), ("padding", ctypes.c_uint16), ("size", c_uint32),
                ("callback", c_void_p), ("userdata", c_void_p)]


def load_sdl():
    name = ctypes.util.find_library("SDL2-2.0") or ctypes.util.find_library("SDL2") or "libSDL2-2.0.so.0"
    sdl = ctypes.CDLL(name)
    sdl.SDL_CreateWindow.restype = c_void_p
    sdl.SDL_CreateWindow.argtypes = [c_char_p, c_int, c_int, c_int, c_int, c_uint32]
    sdl.SDL_CreateRenderer.restype = c_void_p
    sdl.SDL_CreateRenderer.argtypes = [c_void_p, c_int, c_uint32]
    sdl.SDL_CreateTexture.restype = c_void_p
    sdl.SDL_CreateTexture.argtypes = [c_void_p, c_uint32, c_int, c_int, c_int]
    sdl.SDL_UpdateTexture.argtypes = [c_void_p, POINTER(Rect), c_void_p, c_int]
    sdl.SDL_RenderCopy.argtypes = [c_void_p, c_void_p, POINTER(Rect), POINTER(Rect)]
    sdl.SDL_RenderClear.argtypes = [c_void_p]
    sdl.SDL_RenderPresent.argtypes = [c_void_p]
    sdl.SDL_GetRendererOutputSize.argtypes = [c_void_p, POINTER(c_int), POINTER(c_int)]
    sdl.SDL_DestroyTexture.argtypes = [c_void_p]
    sdl.SDL_SetTextureBlendMode.argtypes = [c_void_p, c_int]
    sdl.SDL_SetTextureAlphaMod.argtypes = [c_void_p, c_uint8]
    sdl.SDL_ShowWindow.argtypes = [c_void_p]
    sdl.SDL_HideWindow.argtypes = [c_void_p]
    sdl.SDL_OpenAudioDevice.restype = c_uint32
    sdl.SDL_OpenAudioDevice.argtypes = [c_char_p, c_int, POINTER(AudioSpec), POINTER(AudioSpec), c_int]
    sdl.SDL_QueueAudio.argtypes = [c_uint32, c_void_p, c_uint32]
    sdl.SDL_GetQueuedAudioSize.restype = c_uint32
    sdl.SDL_GetQueuedAudioSize.argtypes = [c_uint32]
    sdl.SDL_ClearQueuedAudio.argtypes = [c_uint32]
    sdl.SDL_PauseAudioDevice.argtypes = [c_uint32, c_int]
    sdl.SDL_GetError.restype = c_char_p
    sdl.SDL_ShowCursor.argtypes = [c_int]
    sdl.SDL_GL_CreateContext.restype = c_void_p
    sdl.SDL_GL_CreateContext.argtypes = [c_void_p]
    sdl.SDL_GL_MakeCurrent.argtypes = [c_void_p, c_void_p]
    sdl.SDL_GL_GetProcAddress.restype = c_void_p
    sdl.SDL_GL_GetProcAddress.argtypes = [c_char_p]
    return sdl


# ------------------------------------------------------------------ OpenGL ----

GL_FRAMEBUFFER, GL_READ, GL_DRAW, GL_RENDERBUFFER = 0x8D40, 0x8CA8, 0x8CA9, 0x8D41
GL_COLOR, GL_DEPTH_STENCIL, GL_RGBA8, GL_DEPTH24_STENCIL8 = 0x8CE0, 0x821A, 0x8058, 0x88F0
GL_COMPLETE, GL_SCISSOR, GL_PACK_BUFFER, GL_PACK_ALIGNMENT, GL_PACK_ROW = 0x8CD5, 0x0C11, 0x88EB, 0x0D05, 0x0D02
GL_BGRA, GL_BYTES, GL_STREAM_READ = 0x80E1, 0x8367, 0x88E1


class Gl:
    """Where a core draws with OpenGL: a context of its own, never seen, whose
    picture is read back after each frame: asked for at one, taken at the next, as
    waiting for the graphics chip each time would leave it idle, slow, and the game late."""

    def __init__(self, sdl, want, width, height):
        self.sdl, self.flip, self.fbo = sdl, want.bottom_left_origin, 0
        core = want.context_type == 3
        for k, v in ((SDL_GL_MAJOR, want.version_major if core else 2), (SDL_GL_MINOR, want.version_minor if core else 1),
                     (SDL_GL_PROFILE, 1 if core else 2)):
            sdl.SDL_GL_SetAttribute(k, v)
        self.window = sdl.SDL_CreateWindow(b"maOS (drawing)", 0, 0, 16, 16, SDL_WINDOW_HIDDEN_OPENGL)
        self.context = sdl.SDL_GL_CreateContext(self.window) if self.window else None
        if not self.context:
            sys.exit("OpenGL: " + sdl.SDL_GetError().decode())
        self.current()
        self.calls = {}
        self.fbo, self.read = self.target(width, height), self.target(width, height)
        self.pixels = ctypes.create_string_buffer(width * height * 4)
        self.buffers = (c_uint * 2)()
        self.gl("glGenBuffers", 2, self.buffers)
        for b in self.buffers:
            self.gl("glBindBuffer", GL_PACK_BUFFER, b)
            self.gl("glBufferData", GL_PACK_BUFFER, c_size_t(width * height * 4), c_void_p(None), GL_STREAM_READ)
        self.turn, self.asked = 0, None           # the size of the picture asked for last

    def current(self):
        self.sdl.SDL_GL_MakeCurrent(self.window, self.context)

    def gl(self, name, *args):
        f = self.calls.get(name)
        if f is None:
            f = self.calls[name] = CFUNCTYPE(c_uint, *(type(a) if isinstance(a, ctypes._SimpleCData) else c_void_p
                                                      if hasattr(a, "_obj") or isinstance(a, ctypes.Array) else c_int
                                                      for a in args))(self.sdl.SDL_GL_GetProcAddress(name.encode()))
        return f(*(ctypes.cast(a, c_void_p) if hasattr(a, "_obj") or isinstance(a, ctypes.Array) else a for a in args))

    def target(self, width, height):
        """A framebuffer: colours, depth, stencil."""
        ids = (c_uint * 3)()
        self.gl("glGenFramebuffers", 1, ids)
        fbo = ids[0]
        self.gl("glBindFramebuffer", GL_FRAMEBUFFER, fbo)
        for kind, at in ((GL_RGBA8, GL_COLOR), (GL_DEPTH24_STENCIL8, GL_DEPTH_STENCIL)):
            self.gl("glGenRenderbuffers", 1, ids)
            self.gl("glBindRenderbuffer", GL_RENDERBUFFER, ids[0])
            self.gl("glRenderbufferStorage", GL_RENDERBUFFER, kind, width, height)
            self.gl("glFramebufferRenderbuffer", GL_FRAMEBUFFER, at, GL_RENDERBUFFER, ids[0])
        if self.gl("glCheckFramebufferStatus", GL_FRAMEBUFFER) != GL_COMPLETE:
            sys.exit("OpenGL: no framebuffer")
        return fbo

    def picture(self, w, h):
        """What the core drew the time before, from the top, as XRGB8888."""
        self.gl("glDisable", GL_SCISSOR)
        self.gl("glBindFramebuffer", GL_READ, self.fbo)
        self.gl("glBindFramebuffer", GL_DRAW, self.read)
        top, bottom = (h, 0) if self.flip else (0, h)
        self.gl("glBlitFramebuffer", 0, 0, w, h, 0, top, w, bottom, 0x4000, 0x2600)
        self.gl("glBindFramebuffer", GL_READ, self.read)
        self.gl("glBindBuffer", GL_PACK_BUFFER, self.buffers[self.turn])
        self.gl("glPixelStorei", GL_PACK_ALIGNMENT, 4)
        self.gl("glPixelStorei", GL_PACK_ROW, 0)
        self.gl("glReadPixels", 0, 0, w, h, GL_BGRA, GL_BYTES, c_void_p(None))      # into the buffer
        if self.asked == (w, h):                  # else the first of its size: that one, waited for
            self.gl("glBindBuffer", GL_PACK_BUFFER, self.buffers[1 - self.turn])
        self.gl("glGetBufferSubData", GL_PACK_BUFFER, c_size_t(0), c_size_t(w * h * 4), self.pixels)
        self.gl("glBindBuffer", GL_PACK_BUFFER, 0)
        self.turn, self.asked = 1 - self.turn, (w, h)
        return ctypes.addressof(self.pixels)


# ------------------------------------------------------------------ player ----

class Player:
    gl = None                                 # where the core draws, when it is with OpenGL

    def __init__(self, a):
        self.a = a
        self.core = ctypes.CDLL(str(pathlib.Path(a.core).resolve()))
        self.held = [0] * 4                   # each player's buttons, as libretro's bitmask
        self.sticks = [(0, 0, 0, 0)] * 4      # each player's, -100 to 100
        self.hw = None                        # what the core draws with, when it is not by itself
        self.options = next((o for c, o in OPTIONS.items() if pathlib.Path(a.core).name.startswith(c)), {})
        self.pixel = 0                        # 0RGB1555 until the core says
        self.frame = None                     # (data pointer, width, height, pitch) of the last frame
        self.variables = {}                   # the core's options: their defaults
        self.values = []                      # kept alive while the core reads them
        self.paused = False
        self.running = True
        self.commands = queue.Queue()
        self.texture = None
        self.texture_size = (0, 0, -1)
        self.notice = None                    # the pill shown: (texture, width, height, since)
        self.kept = None                      # the SRAM as last written
        self.looked = None                    # as last looked at
        self.known = None                     # as the player knows it: at the start, or said saved
        self.looks, self.said = 0, -NOTICE_GAP_S
        self.device = 0                       # the sound card, once open
        self.sdl = None
        self.window = None
        self.aspect, self.fps = 4 / 3, 60.0
        sysdir = str(pathlib.Path(a.system or pathlib.Path(a.game).parent).resolve()).encode()
        savedir = str(pathlib.Path(a.save or a.game).resolve().parent).encode()
        self.dirs = {ENV_GET_SYSTEM_DIRECTORY: c_char_p(sysdir), ENV_GET_SAVE_DIRECTORY: c_char_p(savedir)}
        # The callbacks, kept alive as long as the core.
        self.cb = (ENVIRONMENT(self.environment), VIDEO(self.video), SAMPLE(self.sample), BATCH(self.batch),
                   POLL(lambda: None), STATE(self.input))
        for name, cb in zip(("environment", "video_refresh", "audio_sample", "audio_sample_batch",
                             "input_poll", "input_state"), self.cb, strict=True):
            getattr(self.core, "retro_set_" + name)(cb)

    # The core asks.
    def environment(self, cmd, data):
        cmd &= ~EXPERIMENTAL
        if cmd in self.dirs:
            ctypes.cast(data, POINTER(c_char_p))[0] = self.dirs[cmd].value
            return True
        if cmd == ENV_SET_PIXEL_FORMAT:
            fmt = ctypes.cast(data, POINTER(c_int))[0]
            if fmt not in PIXELS:
                return False
            self.pixel = fmt
            return True
        if cmd in (ENV_GET_CAN_DUPE, ENV_GET_INPUT_BITMASKS):
            if data:
                ctypes.cast(data, POINTER(c_bool))[0] = True
            return True
        if cmd == ENV_GET_CORE_OPTIONS_VERSION:
            ctypes.cast(data, POINTER(c_uint))[0] = 0      # the plain list (SET_VARIABLES)
            return True
        if cmd == ENV_SET_VARIABLES:                       # "Name; first|second": the first is the default
            v = ctypes.cast(data, POINTER(Variable))
            i = 0
            while v[i].key:
                desc = (v[i].value or b"").split(b";", 1)
                self.variables[v[i].key] = desc[1].strip().split(b"|")[0] if len(desc) > 1 else b""
                i += 1
            self.variables.update({k: v for k, v in self.options.items() if k in self.variables})
            return True
        if cmd == ENV_GET_LOG_INTERFACE:                   # the N64's core does not live without
            self.log = LOG(lambda level, text: level >= 3 and print(f"core: {text.decode(errors='replace').strip()}",
                                                                    file=sys.stderr, flush=True))
            ctypes.cast(data, POINTER(LOG))[0] = self.log
            return True
        if cmd == ENV_SET_HW_RENDER:
            hw = ctypes.cast(data, POINTER(HwRender))[0]
            if hw.context_type not in (1, 3):              # OpenGL, and no other
                return False
            self.hw_cb = (FRAMEBUFFER(lambda: self.gl.fbo if self.gl else 0),
                          ADDRESS(lambda name: self.sdl.SDL_GL_GetProcAddress(name)))
            hw.get_current_framebuffer, hw.get_proc_address = self.hw_cb
            self.hw = HwRender.from_buffer_copy(hw)
            return True
        if cmd == ENV_GET_VARIABLE:
            v = ctypes.cast(data, POINTER(Variable))[0]
            value = self.variables.get(v.key)
            if value is None:
                return False
            keep = c_char_p(value)
            self.values.append(keep)
            ctypes.cast(data, POINTER(Variable))[0].value = keep.value
            return True
        if cmd == ENV_GET_VARIABLE_UPDATE:
            ctypes.cast(data, POINTER(c_bool))[0] = False
            return True
        if cmd == ENV_GET_AUDIO_VIDEO_ENABLE:
            ctypes.cast(data, POINTER(c_int))[0] = 3
            return True
        if cmd == ENV_GET_FASTFORWARDING:
            ctypes.cast(data, POINTER(c_bool))[0] = False
            return True
        if cmd == ENV_SET_GEOMETRY:
            g = ctypes.cast(data, POINTER(Geometry))[0]
            self.aspect = g.aspect_ratio if g.aspect_ratio > 0 else g.base_width / max(1, g.base_height)
            return True
        if cmd == ENV_SET_SYSTEM_AV_INFO:
            av = ctypes.cast(data, POINTER(AvInfo))[0]
            self.fps = av.timing.fps or self.fps
            return True
        if cmd in (ENV_SET_MESSAGE, ENV_SET_INPUT_DESCRIPTORS):
            return True
        if cmd == ENV_SHUTDOWN:
            self.running = False
            return True
        return False

    def video(self, data, width, height, pitch):
        if self.gl and data == HW_FRAME:
            if width <= self.size[0] and height <= self.size[1]:
                self.pixel = 1
                self.frame = (self.gl.picture(width, height), width, height, width * 4)
        elif data:                                         # None: the same frame again
            self.frame = (data, width, height, pitch)

    def sample(self, left, right):
        self.audio((c_int16 * 2)(left, right), 1)

    def batch(self, data, frames):
        self.audio(data, frames)
        return frames

    def audio(self, data, frames):
        if self.device:
            self.sdl.SDL_QueueAudio(self.device, ctypes.cast(data, c_void_p), frames * 4)

    def input(self, port, device, index, id_):
        if port <= 3 and device & 0xFF == DEVICE_ANALOG and index < 2 and id_ < 2:
            return self.sticks[port][2 * index + id_] * 0x7FFF // 100
        if port > 3 or device != DEVICE_JOYPAD:
            return 0
        if id_ == ID_JOYPAD_MASK:
            return self.held[port]
        return (self.held[port] >> id_) & 1

    def press(self, player, button, down):
        bit = BUTTONS.get(button)
        if bit is None or not 0 <= player <= 3:
            return
        if down:
            self.held[player] |= 1 << bit
        else:
            self.held[player] &= ~(1 << bit)

    # Saves: the files this was given.
    def save(self):
        if not self.a.save:
            return False
        self.core.retro_get_memory_data.restype = c_void_p
        self.core.retro_get_memory_size.restype = c_size_t
        size = self.core.retro_get_memory_size(MEMORY_SAVE_RAM)
        data = self.core.retro_get_memory_data(MEMORY_SAVE_RAM)
        if not size or not data:
            return False
        write(self.a.save, ctypes.string_at(data, size))
        return True

    def load_save(self):
        if not self.a.save or not os.path.isfile(self.a.save):
            return
        self.core.retro_get_memory_data.restype = c_void_p
        self.core.retro_get_memory_size.restype = c_size_t
        size = self.core.retro_get_memory_size(MEMORY_SAVE_RAM)
        data = self.core.retro_get_memory_data(MEMORY_SAVE_RAM)
        body = pathlib.Path(self.a.save).read_bytes()
        if size and data:
            ctypes.memmove(data, body, min(size, len(body)))

    def save_state(self):
        self.core.retro_serialize_size.restype = c_size_t
        size = self.core.retro_serialize_size()
        buf = ctypes.create_string_buffer(size)
        self.core.retro_serialize.restype = c_bool
        if not size or not self.core.retro_serialize(buf, c_size_t(size)):
            return False
        write(self.a.state, buf.raw)
        return True

    def load_state(self):
        if not self.a.state or not os.path.isfile(self.a.state):
            return False
        body = pathlib.Path(self.a.state).read_bytes()
        self.core.retro_unserialize.restype = c_bool
        return bool(self.core.retro_unserialize(body, c_size_t(len(body))))

    # The shell, on standard input.
    def read_commands(self):
        for line in sys.stdin:
            self.commands.put(line.split())
        self.commands.put(["quit"])

    def command(self, w):
        if not w:
            return
        if self.gl:
            self.gl.current()                              # a state is made of what is drawn too
        if w[0] == "pad" and len(w) == 4 and w[1].isdigit():
            if not self.paused:                            # the menu has the controller meanwhile
                self.press(int(w[1]), w[2], w[3] == "1")
        elif w[0] == "axes" and len(w) == 6 and w[1] in ("0", "1", "2", "3"):
            if not self.paused:
                self.sticks[int(w[1])] = tuple(max(-100, min(100, int(v))) for v in w[2:])
        elif w[0] == "pause":
            self.look(settled=True)                        # a save just made: said with the menu
            self.paused = True
            self.held = [0] * 4
            self.sticks = [(0, 0, 0, 0)] * 4
            if self.device:
                self.sdl.SDL_PauseAudioDevice(self.device, 1)
        elif w[0] == "resume":
            self.paused = False
            if self.device:
                self.sdl.SDL_ClearQueuedAudio(self.device)
                self.sdl.SDL_PauseAudioDevice(self.device, 0)
        elif w[0] == "save":
            say("saved" if self.save() else "no-save")
        elif w[0] == "notice" and len(w) == 2 and w[1] in ("saved", "failed"):
            self.pill(w[1])
        elif w[0] == "frame" and len(w) == 2:
            say("frame" if self.frame and self.bmp(w[1]) else "no-frame")
        elif w[0] == "hide" and self.window:              # maOS's page in front (its pause menu)
            self.sdl.SDL_HideWindow(self.window)
        elif w[0] == "show" and self.window:
            self.sdl.SDL_ShowWindow(self.window)
        elif w[0] == "save-state" and self.a.state:
            say("state-saved" if self.save_state() else "state-failed")
        elif w[0] == "load-state" and self.a.state:
            say("state-loaded" if self.load_state() else "state-missing")
            self.looked = None                             # another moment of the game: nothing the player saved
        elif w[0] == "quit":
            self.running = False

    # ------------------------------------------------------------- main ----
    def run(self):
        a = self.a
        self.sdl = sdl = load_sdl()
        if sdl.SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO) != 0:
            sys.exit("SDL: " + sdl.SDL_GetError().decode())
        self.core.retro_init()
        info = SystemInfo()
        self.core.retro_get_system_info(byref(info))
        game = GameInfo(path=str(pathlib.Path(a.game).resolve()).encode())
        if not info.need_fullpath:
            body = pathlib.Path(a.game).read_bytes()
            self.rom = ctypes.create_string_buffer(body, len(body))
            game.data, game.size = ctypes.cast(self.rom, c_void_p), len(body)
        self.core.retro_load_game.restype = c_bool
        if not self.core.retro_load_game(byref(game)):
            sys.exit("the core does not take this game")
        av = AvInfo()
        self.core.retro_get_system_av_info(byref(av))
        g = av.geometry
        self.aspect = g.aspect_ratio if g.aspect_ratio > 0 else g.base_width / max(1, g.base_height)
        self.fps = av.timing.fps or 60.0
        if self.hw:
            self.size = max(g.max_width, g.base_width), max(g.max_height, g.base_height)
            self.gl = Gl(sdl, self.hw, *self.size)
            self.hw.context_reset()
        self.load_save()

        flags = 0 if a.window else SDL_WINDOW_FULLSCREEN_DESKTOP
        self.window = sdl.SDL_CreateWindow(b"maOS", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                                           g.base_width * 3, g.base_height * 3, flags)
        self.renderer = sdl.SDL_CreateRenderer(self.window, -1, 0) if self.window else None
        if not self.renderer:
            sys.exit("SDL: " + sdl.SDL_GetError().decode())
        sdl.SDL_ShowCursor(0)
        want, got = AudioSpec(), AudioSpec()
        want.freq, want.format, want.channels, want.samples = int(round(av.timing.sample_rate or 48000)), AUDIO_S16, 2, 1024
        self.device = sdl.SDL_OpenAudioDevice(None, 0, byref(want), byref(got), 0)
        if self.device:
            sdl.SDL_PauseAudioDevice(self.device, 0)
        bytes_per_frame = want.freq / self.fps * 4

        threading.Thread(target=self.read_commands, daemon=True).start()
        say(f"ready {g.base_width}x{g.base_height} {self.fps:.2f}")
        event = (ctypes.c_ubyte * 64)()
        step = 1.0 / self.fps
        next_at = time.perf_counter()
        frames, last_look = 0, time.monotonic()
        while self.running:
            while sdl.SDL_PollEvent(event):
                self.sdl_event(event)
            while not self.commands.empty():
                self.command(self.commands.get())
            if not self.running:
                break
            if self.paused:
                time.sleep(0.02)
                next_at = time.perf_counter()
                continue
            if self.gl:
                self.gl.current()                          # the window's own drawing took it
            self.core.retro_run()
            self.show()
            frames += 1
            if a.frames and frames >= a.frames:
                break
            if time.monotonic() - last_look > LOOK_S:
                last_look = time.monotonic()
                self.look()
            # Paced by the clock, and the sound never far behind.
            next_at += step
            wait = next_at - time.perf_counter()
            if self.device and sdl.SDL_GetQueuedAudioSize(self.device) > bytes_per_frame * 6:
                wait = max(wait, step)
            if wait > 0:
                time.sleep(wait)
            elif wait < -0.25:
                next_at = time.perf_counter()              # far behind: start again from now
        if a.shot and self.frame:
            self.shot(a.shot)
        self.save()
        say("quit")
        if self.gl:
            self.gl.current()
        self.core.retro_unload_game()
        self.core.retro_deinit()
        sdl.SDL_Quit()

    def sram(self):
        self.core.retro_get_memory_data.restype = c_void_p
        self.core.retro_get_memory_size.restype = c_size_t
        size = self.core.retro_get_memory_size(MEMORY_SAVE_RAM)
        data = self.core.retro_get_memory_data(MEMORY_SAVE_RAM)
        return ctypes.string_at(data, size) if size and data else None

    def look(self, settled=False):
        """The game's own save (SRAM), written as soon as it changed and stays the
        same for two looks: the player saved. A game that writes there all the
        time never settles: written every 30 s, without a word."""
        now = self.sram() if self.a.save else None
        if now is None:
            return
        if self.looked is None:                            # what the game had, or made by itself
            self.looked = self.known = now
            return
        settled = settled or now == self.looked
        self.looked = now
        self.looks += 1
        new = settled and now != self.known
        if not new and (self.looks % KEEP_LOOKS or now == self.kept):
            return
        if not self.save():
            return
        self.kept = now
        if new:
            self.known = now
            new = time.monotonic() - self.said >= NOTICE_GAP_S
            if new:
                self.said = time.monotonic()
        say("saved new" if new else "saved")               # the shell keeps it

    def pill(self, name):
        """The interface's pill (tools/dock/save-pill.mjs makes its picture), over the game for a moment."""
        try:
            w, h, pixels = png(pathlib.Path(__file__).resolve().parent / f"save-{name}.png")
        except (OSError, ValueError, zlib.error) as e:
            print(f"notice: {e}", file=sys.stderr, flush=True)
            return
        if self.notice:
            self.sdl.SDL_DestroyTexture(self.notice[0])
        texture = self.sdl.SDL_CreateTexture(self.renderer, PIXELS_RGBA, 0, w, h)
        self.sdl.SDL_UpdateTexture(texture, None, pixels, w * 4)
        self.sdl.SDL_SetTextureBlendMode(texture, 1)
        self.notice = (texture, w, h, time.monotonic())

    def show_notice(self, ow, oh):
        texture, w, h, since = self.notice
        t = time.monotonic() - since
        if t >= NOTICE_S:
            self.sdl.SDL_DestroyTexture(texture)
            self.notice = None
            return
        self.sdl.SDL_SetTextureAlphaMod(texture, int(255 * min(1, t / FADE_S, (NOTICE_S - t) / FADE_S)))
        dw, dh = w * oh // 1080, h * oh // 1080            # made for a screen of 1080 lines
        self.sdl.SDL_RenderCopy(self.renderer, texture, None, byref(Rect((ow - dw) // 2, 0, dw, dh)))

    def show(self):
        if not self.frame:
            return
        sdl = self.sdl
        data, w, h, pitch = self.frame
        fmt, _ = PIXELS[self.pixel]
        if self.texture_size[0] < w or self.texture_size[1] < h or self.texture_size[2] != self.pixel:
            if self.texture:
                sdl.SDL_DestroyTexture(self.texture)
            self.texture = sdl.SDL_CreateTexture(self.renderer, fmt, SDL_TEXTUREACCESS_STREAMING, max(w, 1), max(h, 1))
            self.texture_size = (w, h, self.pixel)
        src = Rect(0, 0, w, h)
        sdl.SDL_UpdateTexture(self.texture, byref(src), data, pitch)
        ow, oh = c_int(), c_int()
        sdl.SDL_GetRendererOutputSize(self.renderer, byref(ow), byref(oh))
        # The game's shape, as large as the screen allows.
        dw = min(ow.value, int(oh.value * self.aspect))
        dh = min(oh.value, int(dw / self.aspect))
        dst = Rect((ow.value - dw) // 2, (oh.value - dh) // 2, dw, dh)
        sdl.SDL_RenderClear(self.renderer)
        sdl.SDL_RenderCopy(self.renderer, self.texture, byref(src), byref(dst))
        if self.notice:
            self.show_notice(ow.value, oh.value)
        sdl.SDL_RenderPresent(self.renderer)

    def rgb_rows(self):
        """The last frame, row by row, as bytes of R, G, B."""
        data, w, h, pitch = self.frame
        raw = ctypes.string_at(data, pitch * h)
        size = PIXELS[self.pixel][1]
        for y in range(h):
            row = raw[y * pitch:y * pitch + w * size]
            out = bytearray(3 * w)
            if self.pixel == 1:                            # by whole columns: these pictures may be large
                out[0::3], out[1::3], out[2::3] = row[2::4], row[1::4], row[0::4]
                yield bytes(out)
                continue
            for x in range(w):
                v = row[2 * x] | row[2 * x + 1] << 8
                if self.pixel == 2:
                    r, gr, b = (v >> 11) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3
                else:
                    r, gr, b = ((v >> 10) & 31) << 3, ((v >> 5) & 31) << 3, (v & 31) << 3
                out[3 * x:3 * x + 3] = bytes((r, gr, b))
            yield bytes(out)

    def bmp(self, path):
        """The last frame as a BMP picture (24 bits, rows from the bottom), its shape kept."""
        _, w, h, _ = self.frame
        rows = list(self.rgb_rows())
        pad = (4 - (3 * w) % 4) % 4
        body = bytearray()
        for row in reversed(rows):
            bgr = bytearray(3 * w)
            bgr[0::3], bgr[1::3], bgr[2::3] = row[2::3], row[1::3], row[0::3]
            body += bgr + bytes(pad)
        header = b"BM" + (54 + len(body)).to_bytes(4, "little") + bytes(4) + (54).to_bytes(4, "little")
        info = ((40).to_bytes(4, "little") + w.to_bytes(4, "little") + h.to_bytes(4, "little", signed=True)
                + (1).to_bytes(2, "little") + (24).to_bytes(2, "little") + bytes(4) + len(body).to_bytes(4, "little")
                + (2835).to_bytes(4, "little") * 2 + bytes(8))
        write(path, header + info + bytes(body))
        return True

    def shot(self, path):
        """The last frame as a PPM picture (tests)."""
        _, w, h, _ = self.frame
        write(path, b"P6 %d %d 255\n" % (w, h) + b"".join(self.rgb_rows()))

    def sdl_event(self, e):
        kind = int.from_bytes(bytes(e[0:4]), "little")
        if kind == SDL_QUIT:
            self.running = False
        elif kind in (SDL_KEYDOWN, SDL_KEYUP):
            sym = int.from_bytes(bytes(e[20:24]), "little")
            if sym == KEY_PAUSE and kind == SDL_KEYDOWN:
                say("pause")
            elif sym in KEYS and not self.paused:
                self.press(0, KEYS[sym], kind == SDL_KEYDOWN)


def png(path):
    """(width, height, RGBA bytes) of a PNG as tools/dock/save-pill.mjs writes them."""
    raw = pathlib.Path(path).read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n" or raw[24:29] != b"\x08\x06\0\0\0":
        raise ValueError(f"{path}: not the PNG expected")
    w, h = int.from_bytes(raw[16:20], "big"), int.from_bytes(raw[20:24], "big")
    body, at = b"", 8
    while at < len(raw):
        size = int.from_bytes(raw[at:at + 4], "big")
        if raw[at + 4:at + 8] == b"IDAT":
            body += raw[at + 8:at + 8 + size]
        at += size + 12
    data, line = zlib.decompress(body), w * 4 + 1
    if any(data[y * line] for y in range(h)):              # unfiltered rows only: read at once, the game does not wait
        raise ValueError(f"{path}: filtered rows")
    return w, h, b"".join(data[y * line + 1:(y + 1) * line] for y in range(h))


def write(path, body):
    """Whole or not at all: a save is never left half written."""
    tmp = str(path) + ".new"
    with open(tmp, "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def say(line):
    print(line, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--core", required=True, help="the libretro core (.so), one of the pinned ones")
    ap.add_argument("--game", required=True)
    ap.add_argument("--save", help="the game's own save (SRAM), read at start, written at the end")
    ap.add_argument("--state", help="the pause menu's save (save-state, load-state)")
    ap.add_argument("--system", help="the core's system folder (BIOS); default: the game's folder")
    ap.add_argument("--window", action="store_true", help="a window, not the whole screen (tests)")
    ap.add_argument("--frames", type=int, default=0, help="stop after this many frames (tests)")
    ap.add_argument("--shot", help="the last frame, as a PPM picture (tests)")
    a = ap.parse_args()
    Player(a).run()


if __name__ == "__main__":
    main()
