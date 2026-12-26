#!/usr/bin/env python3
"""The Dock's player (dock/maos-play.py) with a real pinned core, no screen:

  python3 tools/ci/play-test.py [--cores DIR]

The core is fceumm, x86-64, from the pinned release (tools/cores/cores.json),
checked by its SHA-256; --cores: a folder that already holds its zip. The
game is made here (tools/ci/make-test-nes.py). Checks the picture, the
controller, the game's own save both ways, and the pause menu's save.
"""
import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
failed = checked = 0


def check(ok, what):
    global failed, checked
    checked += 1
    if not ok:
        failed += 1
    print(("ok   " if ok else "FAIL ") + what, flush=True)


def play(core, work, lines, frames):
    """The player, a line of input at each of the given times; its output."""
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    p = subprocess.Popen([sys.executable, str(ROOT / "dock/maos-play.py"), "--core", str(core), "--game",
                          str(work / "test.nes"), "--save", str(work / "test.srm"), "--state", str(work / "test.state"),
                          "--window", "--frames", str(frames), "--shot", str(work / "shot.ppm")],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, text=True)
    start = time.monotonic()
    for at, line in lines:
        time.sleep(max(0, at - (time.monotonic() - start)))
        p.stdin.write(line + "\n")
        p.stdin.flush()
    out, _ = p.communicate(timeout=60)
    return p.returncode, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cores", help="a folder that holds the pinned zips already")
    a = ap.parse_args()
    pinned = json.loads((ROOT / "tools/cores/cores.json").read_text())
    f = pinned["cores"]["fceumm"]["files"]["x86_64-linux"]
    work = pathlib.Path(tempfile.mkdtemp(prefix="maos-play-"))
    zpath = pathlib.Path(a.cores) / f["file"] if a.cores else work / f["file"]
    if not zpath.is_file():
        url = f"https://github.com/{pinned['repo']}/releases/download/{pinned['release']}/{f['file']}"
        urllib.request.urlretrieve(url, zpath)
    check(hashlib.sha256(zpath.read_bytes()).hexdigest() == f["sha256"], "the core is the pinned one (SHA-256)")
    with zipfile.ZipFile(zpath) as z:
        z.extractall(work)
    core = next(work.glob("*_libretro.so"))
    subprocess.run([sys.executable, str(ROOT / "tools/ci/make-test-nes.py"), str(work / "test.nes")], check=True)

    # First: A held (the console's "east"), the pause menu's save.
    code, out = play(core, work, [(0.4, "pad 0 east 1"), (1.2, "save-state")], 150)
    check(code == 0 and out.startswith("ready 256x224 "), "the player starts the game (" + out.split("\n")[0] + ")")
    raw = (work / "shot.ppm").read_bytes()
    pixel = raw[raw.index(b"255\n") + 4:][:3]
    check(pixel[2] > 200 and pixel[0] < 120, f"the game's picture comes (light blue: {pixel.hex()})")
    srm = (work / "test.srm").read_bytes()
    check(len(srm) == 8192 and srm[0] == 0x5A, "the game's own save is written at the end (SRAM)")
    check(srm[1] == 1, "the console's button reaches the game (east is A)")
    check("state-saved" in out and (work / "test.state").stat().st_size > 0, "the pause menu's save is written")
    check(not list(work.glob("*.new")), "no half-written file left")

    # Again, the save read back at the start; the state loaded; pause and resume.
    (work / "test.srm").write_bytes(srm[:2] + b"\x77" + srm[3:])
    code, out = play(core, work, [(0.3, "pause"), (0.6, "pad 0 east 1"), (0.8, "resume")], 120)
    srm = (work / "test.srm").read_bytes()
    check(srm[2] == 0x77, "the game's own save is read at the start (kept through the game)")
    check(srm[1] == 0, "a button pressed while paused does not reach the game")
    code, out = play(core, work, [(0.3, "load-state")], 60)
    check("state-loaded" in out, "the pause menu's save loads")
    code, out = play(core, work, [(0.3, "quit")], 0)
    check(code == 0 and out.rstrip().endswith("quit"), "quit: the player stops, its save written")

    # The player saves in the game: said once, once it stays; what the game had at its start is not.
    code, out = play(core, work, [(0.3, "notice saved"), (2.6, "pad 0 east 1"), (7, "notice failed"), (7.3, "quit")], 0)
    check(out.split("\n").count("saved new") == 1, "a save made in the game is said, once (" + out.replace("\n", ", ") + ")")
    code, out = play(core, work, [(2.6, "pad 0 east 1"), (3, "pause"), (3.3, "quit")], 0)
    check("saved new" in out, "and at once when the game is paused")
    code, out = play(core, work, [(4.5, "load-state"), (9, "quit")], 0)
    check("saved new" not in out, "not when another moment of the game is loaded")
    print(f"play: {checked} checks, {failed} failures ({work})")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
