#!/usr/bin/env python3
"""A tiny NES game for the Dock's player test (tools/ci/play-test.py), made
here byte by byte, so that no game of anyone else's is needed: it paints the
screen light blue, writes 0x5A in its battery save (SRAM $6000), and copies
the A button of controller 1 to $6001 forever.

  python3 tools/ci/make-test-nes.py out.nes
"""
import sys

code = bytes([
    0x78, 0xD8, 0xA2, 0xFF, 0x9A,                  # sei; cld; ldx #$ff; txs
    0x2C, 0x02, 0x20, 0x10, 0xFB,                  # wait for a frame: bit $2002; bpl
    0x2C, 0x02, 0x20, 0x10, 0xFB,                  # and another
    0xA9, 0x3F, 0x8D, 0x06, 0x20, 0xA9, 0x00, 0x8D, 0x06, 0x20,   # PPU address $3f00
    0xA9, 0x21, 0x8D, 0x07, 0x20,                  # the backdrop: light blue
    0xA9, 0x00, 0x8D, 0x06, 0x20, 0x8D, 0x06, 0x20,
    0xA9, 0x08, 0x8D, 0x01, 0x20,                  # show the background
    0xA9, 0x5A, 0x8D, 0x00, 0x60,                  # SRAM $6000 = $5a
])
loop = 0x8000 + len(code)
code += bytes([
    0xA9, 0x01, 0x8D, 0x16, 0x40, 0xA9, 0x00, 0x8D, 0x16, 0x40,   # read controller 1
    0xAD, 0x16, 0x40, 0x29, 0x01, 0x8D, 0x01, 0x60,                # its A button to $6001
    0x4C, loop & 0xFF, loop >> 8,                                  # again
])
rti = 0x8000 + len(code)
code += bytes([0x40])                              # rti (NMI and IRQ, never used)
prg = bytearray(code.ljust(0x4000, b"\xEA"))
prg[0x3FFA:0x4000] = bytes([rti & 0xFF, rti >> 8, 0x00, 0x80, rti & 0xFF, rti >> 8])
header = b"NES\x1a" + bytes([1, 1, 0x02, 0]) + bytes(8)   # 16 KB code, 8 KB pictures, battery
with open(sys.argv[1], "wb") as f:
    f.write(header + bytes(prg) + bytes(0x2000))
