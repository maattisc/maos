#!/usr/bin/env python3
"""maOS Dock: the whole range of colours to a TV that takes it (docs/KUBB.md).

At a TV's modes, Intel's driver sends reduced ones (16 to 235) unless told
otherwise: duller on many TVs. A TV that says in its EDID that the range can
be chosen is sent the full one, and told so. Run by session.sh just before
cage: only while nothing draws on the screen can a program set this.
Does nothing elsewhere (another driver, a TV that does not say).
"""
import ctypes
import fcntl
import glob
import os
import struct
import sys

CONNECTOR = 0xC0C0C0C0
RESOURCES, PROPERTY, PROPERTIES, SET = 0xA0, 0xAA, 0xB9, 0xBA


def call(fd, nr, fmt, *values):
    buf = bytearray(struct.pack(fmt, *values))
    fcntl.ioctl(fd, (3 << 30) | (len(buf) << 16) | (0x64 << 8) | nr, buf, True)
    return struct.unpack(fmt, buf)


def connectors(fd):
    fmt = "<4Q8I"
    n = call(fd, RESOURCES, fmt, *[0] * 12)[6]
    ids = (ctypes.c_uint32 * n)()
    call(fd, RESOURCES, fmt, 0, 0, ctypes.addressof(ids), 0, 0, 0, n, 0, 0, 0, 0, 0)
    return list(ids)


def properties(fd, connector):
    """{name: (id, value)}"""
    n = call(fd, PROPERTIES, "<QQIII4x", 0, 0, 0, connector, CONNECTOR)[2]
    ids, values = (ctypes.c_uint32 * n)(), (ctypes.c_uint64 * n)()
    call(fd, PROPERTIES, "<QQIII4x", ctypes.addressof(ids), ctypes.addressof(values), n, connector, CONNECTOR)
    out = {}
    for i, v in zip(ids, values, strict=True):
        name = call(fd, PROPERTY, "<QQII32sII", 0, 0, i, 0, b"", 0, 0)[4]
        out[name.split(b"\0")[0].decode()] = (i, v)
    return out


def takes_full(edid):
    """The CTA block's "RGB quantization range selectable"."""
    for at in range(128, len(edid) - 127, 128):
        block, i = edid[at:at + 128], 4
        while block[0] == 2 and i < min(block[2], 126):
            if block[i] >> 5 == 7 and block[i + 1] == 0:
                return bool(block[i + 2] & 0x40)
            i += (block[i] & 31) + 1
    return False


def main():
    for card in sorted(glob.glob("/dev/dri/card*")):
        fd = os.open(card, os.O_RDWR | os.O_CLOEXEC)
        try:
            for c in connectors(fd):
                p = properties(fd, c)
                if "Broadcast RGB" not in p:
                    continue
                # Its EDID, by the name the system gives this connector.
                folder = next((d for d in glob.glob(f"/sys/class/drm/{os.path.basename(card)}-*")
                               if open(d + "/connector_id").read().strip() == str(c)), None)
                edid = open(folder + "/edid", "rb").read() if folder else b""
                want = 1 if takes_full(edid) else 0           # Full, else Automatic
                if "--show" in sys.argv:
                    print(os.path.basename(folder or str(c)), "now", p["Broadcast RGB"][1], "wanted", want)
                elif p["Broadcast RGB"][1] != want:
                    call(fd, SET, "<QIII4x", want, p["Broadcast RGB"][0], c, CONNECTOR)
                    print(os.path.basename(folder or str(c)), "colours:", "full range" if want else "automatic")
        except OSError as e:
            print(f"{card}: {e}", file=sys.stderr)
        finally:
            os.close(fd)


if __name__ == "__main__":
    main()
